"""Servicios de recetas: costos, porciones y nutrición.

La lógica vive aquí, separada de la API, para poder reutilizarla desde vistas
web, serializers, comandos de gestión o cualquier otro adaptador.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.utils import timezone

from apps.catalogo.models import Ingrediente, Producto, RecetaIngrediente
from apps.core.exceptions import DatosInvalidosError

CENTAVOS = Decimal("0.01")
NUTRIENTES = ("calorias", "azucares", "grasas", "carbohidratos", "proteinas")


def redondear(valor: Decimal) -> Decimal:
    return Decimal(valor).quantize(CENTAVOS, rounding=ROUND_HALF_UP)


def calcular_costo_receta(producto: Producto) -> Decimal:
    """Suma el precio proporcional de cada insumo de la receta."""
    total = Decimal("0")
    detalles = producto.receta_ingredientes.select_related("ingrediente")
    for detalle in detalles:
        total += detalle.costo_linea
    return redondear(total)


def calcular_costo_por_porcion(producto: Producto) -> Decimal:
    return redondear(calcular_costo_receta(producto) / Decimal(producto.porciones or 1))


def recalcular_costos(producto_id: int) -> Producto | None:
    """Actualiza la caché de costos de un producto sin disparar nuevas señales."""
    producto = Producto.objects.filter(pk=producto_id).first()
    if producto is None:
        return None
    total = calcular_costo_receta(producto)
    porcion = redondear(total / Decimal(producto.porciones or 1))
    Producto.objects.filter(pk=producto_id).update(
        costo_receta=total, costo_por_porcion=porcion
    )
    return Producto.objects.get(pk=producto_id)


def recalcular_todos_los_costos() -> list[Producto]:
    ids = list(Producto.objects.values_list("pk", flat=True))
    return [p for p in (recalcular_costos(pid) for pid in ids) if p is not None]


def actualizar_precio(ingrediente: Ingrediente, nuevo_precio: Decimal) -> Ingrediente:
    """Cambia el precio; las señales recalculan los productos que lo usan."""
    try:
        ingrediente.precio_unitario = Decimal(nuevo_precio)
    except Exception as exc:  # noqa: BLE001
        raise DatosInvalidosError("Precio unitario no válido.", codigo="precio_invalido") from exc
    if ingrediente.precio_unitario < 0:
        raise DatosInvalidosError("El precio no puede ser negativo.", codigo="precio_invalido")
    ingrediente.precio_actualizado_en = timezone.now()
    ingrediente.save(
        update_fields=["precio_unitario", "precio_actualizado_en"]
    )
    return ingrediente


def calcular_nutricion(producto: Producto) -> dict:
    """Totales y valores por porción desde la tabla nutricional local.

    Los nutrientes están almacenados por cada 100 g/ml/unidad base, por lo que
    el factor de escala es `cantidad_en_base / 100`.
    """
    totales = {n: Decimal("0") for n in NUTRIENTES}
    detalles = producto.receta_ingredientes.select_related("ingrediente")

    for detalle in detalles:
        ingrediente = detalle.ingrediente
        factor = ingrediente.cantidad_a_base(detalle.cantidad) / Decimal("100")
        for nutriente in NUTRIENTES:
            totales[nutriente] += getattr(ingrediente, nutriente) * factor

    porciones = Decimal(producto.porciones or 1)
    return {
        "producto": producto.descripcion,
        "porciones": producto.porciones,
        "unidades": "calorías en kcal; resto en gramos por 100 g/ml/u del ingrediente",
        "totales": {n: redondear(v) for n, v in totales.items()},
        "por_porcion": {n: redondear(v / porciones) for n, v in totales.items()},
    }


@transaction.atomic
def reemplazar_receta(producto: Producto, items: list[dict]) -> list[RecetaIngrediente]:
    """Reemplaza por completo la receta de un producto de forma atómica."""
    vistos: set[int] = set()
    normalizados: list[dict] = []
    for item in items or []:
        try:
            valor = (
                item.get("ingrediente")
                or item.get("ingrediente_id")
                or item.get("id_ingrediente")
            )
            # DRF entrega instancias del modelo; la API interna acepta IDs.
            ingrediente_id = valor.pk if hasattr(valor, "pk") else int(valor)
            cantidad = Decimal(str(item.get("cantidad")))
        except (TypeError, ValueError):
            raise DatosInvalidosError(
                "Cada ítem requiere ingrediente y cantidad válidos.", codigo="receta_invalida"
            )
        if ingrediente_id in vistos:
            raise DatosInvalidosError(
                "Un ingrediente no puede repetirse en la receta.", codigo="receta_duplicada"
            )
        if cantidad < 0:
            raise DatosInvalidosError(
                "La cantidad no puede ser negativa.", codigo="cantidad_invalida"
            )
        vistos.add(ingrediente_id)
        normalizados.append({"ingrediente_id": ingrediente_id, "cantidad": cantidad})

    encontrados = set(
        Ingrediente.objects.filter(pk__in=vistos, activo=True).values_list("pk", flat=True)
    )
    faltantes = vistos - encontrados
    if faltantes:
        raise DatosInvalidosError(
            f"Ingrediente(s) no disponible(s): {sorted(faltantes)}.",
            codigo="ingrediente_invalido",
        )

    producto.receta_ingredientes.all().delete()
    creados = []
    for linea in normalizados:
        creados.append(RecetaIngrediente.objects.create(producto=producto, **linea))
    producto.refresh_from_db()
    return creados
