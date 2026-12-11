"""Servicio transaccional de ventas (port de VentaService.java)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.catalogo.models import Producto
from apps.core.exceptions import DatosInvalidosError, ProductoVencidoError, StockInsuficienteError
from apps.usuarios.models import Cliente, Empleado
from apps.ventas.models import DetalleVenta, Ingreso, Venta

CERO = Decimal("0.00")


def _nombre_cliente(cliente_nombre: str | None, cliente_id: int | None) -> str:
    """Nombre libre obligatorio; admite ventas históricas con perfil de cliente."""
    if cliente_nombre is not None:
        nombre = str(cliente_nombre).strip()
        if not nombre:
            raise DatosInvalidosError("El nombre del cliente es obligatorio.", codigo="cliente_invalido")
        if len(nombre) > 100:
            raise DatosInvalidosError("El nombre del cliente es demasiado largo.", codigo="cliente_invalido")
        return nombre
    if cliente_id:
        cliente = Cliente.objects.select_related("usuario").filter(pk=cliente_id).first()
        if cliente:
            return cliente.usuario.nombre
    return "Venta de mostrador"


@transaction.atomic
def registrar_venta(
    *,
    empleado_id: int,
    fecha: date | None,
    medio_pago: str,
    items: list[dict],
    estado: str = Venta.ESTADO_PAGADO,
    cliente_id: int | None = None,
    cliente_nombre: str | None = None,
) -> Venta:
    """Registra una venta multi-producto validando stock, caducidad y cantidades."""
    nombre_cliente = _nombre_cliente(cliente_nombre, cliente_id)
    fecha = fecha or timezone.localdate()
    if fecha > timezone.localdate():
        raise DatosInvalidosError("La fecha de la venta no puede ser futura.", codigo="fecha_invalida")
    if not items:
        raise DatosInvalidosError("Agrega al menos un producto al carrito.", codigo="carrito_vacio")
    if medio_pago not in dict(Venta.MEDIOS_PAGO):
        raise DatosInvalidosError("Medio de pago no válido.", codigo="medio_pago_invalido")
    if estado not in dict(Venta.ESTADOS):
        raise DatosInvalidosError("Estado de venta no válido.", codigo="estado_invalido")

    try:
        empleado = Empleado.objects.select_related("usuario").get(pk=empleado_id)
    except Empleado.DoesNotExist as exc:
        raise DatosInvalidosError("Empleado responsable no válido.", codigo="empleado_invalido") from exc

    # Consolidar cantidades por producto (si el carrito repite el mismo producto).
    cantidades: dict[int, int] = {}
    for item in items:
        try:
            producto_id = int(item.get("producto_id") or item.get("id_producto"))
            cantidad = int(item.get("cantidad") or 0)
        except (TypeError, ValueError) as exc:
            raise DatosInvalidosError("Cada ítem requiere producto_id y cantidad.", codigo="item_invalido") from exc
        if cantidad <= 0:
            raise DatosInvalidosError("La cantidad debe ser mayor que cero.", codigo="cantidad_invalida")
        cantidades[producto_id] = cantidades.get(producto_id, 0) + cantidad

    productos = {
        p.pk: p
        for p in Producto.objects.select_for_update().filter(pk__in=cantidades.keys())
    }
    faltantes = set(cantidades) - set(productos)
    if faltantes:
        raise DatosInvalidosError(f"Producto(s) no encontrado(s): {sorted(faltantes)}.", codigo="producto_invalido")

    hoy = timezone.localdate()
    total = CERO
    lineas = []
    for producto_id, cantidad in cantidades.items():
        producto = productos[producto_id]
        if producto.fecha_caducidad and producto.fecha_caducidad < hoy:
            raise ProductoVencidoError(
                f"{producto.descripcion} está vencido desde {producto.fecha_caducidad} y no se puede vender.",
                codigo="producto_vencido",
            )
        if producto.stock < cantidad:
            raise StockInsuficienteError(
                f"Stock insuficiente para {producto.descripcion} (disponible: {producto.stock}, "
                f"solicitado: {cantidad}).",
                codigo="stock_insuficiente",
            )
        subtotal = (producto.precio * cantidad).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        total += subtotal
        lineas.append(
            {
                "producto": producto,
                "cantidad": cantidad,
                "precio_unitario": producto.precio,
                "subtotal": subtotal,
            }
        )

    venta = Venta.objects.create(
        fecha=fecha,
        total=total,
        medio_pago=medio_pago,
        estado=estado,
        empleado=empleado,
        cliente_id=cliente_id,
        cliente_nombre=nombre_cliente,
    )
    for linea in lineas:
        DetalleVenta.objects.create(venta=venta, **linea)

    # Recargar para reflejar stock descontado por las señales.
    venta.refresh_from_db()
    return venta


@transaction.atomic
def eliminar_venta(venta: Venta):
    """Elimina la venta; las señales restauran el stock de cada detalle."""
    venta.delete()


@transaction.atomic
def cambiar_estado(venta: Venta, nuevo_estado: str) -> Venta:
    """Máquina de estados simple. Al cancelar se restaura stock y se anulan ingresos."""
    transiciones = {
        Venta.ESTADO_PENDIENTE: {Venta.ESTADO_PAGADO, Venta.ESTADO_CANCELADO},
        Venta.ESTADO_PAGADO: {Venta.ESTADO_ENTREGADO, Venta.ESTADO_CANCELADO},
        Venta.ESTADO_ENTREGADO: set(),
        Venta.ESTADO_CANCELADO: set(),
    }
    if nuevo_estado not in dict(Venta.ESTADOS):
        raise DatosInvalidosError("Estado de venta no válido.", codigo="estado_invalido")
    if nuevo_estado == venta.estado:
        return venta
    if nuevo_estado not in transiciones.get(venta.estado, set()):
        raise DatosInvalidosError(
            f"No se puede pasar de «{venta.get_estado_display()}» a «{dict(Venta.ESTADOS).get(nuevo_estado)}».",
            codigo="transicion_invalida",
        )

    if nuevo_estado == Venta.ESTADO_CANCELADO and not venta.stock_restaurado:
        for detalle in venta.detalles.select_related("producto"):
            Producto.objects.filter(pk=detalle.producto_id).update(stock=F("stock") + detalle.cantidad)
        Ingreso.objects.filter(detalle_venta__venta=venta).delete()
        venta.stock_restaurado = True

    venta.estado = nuevo_estado
    venta.save(update_fields=["estado", "stock_restaurado"])
    return venta


def validar_items(items) -> list[dict]:
    """Normaliza y valida la estructura mínima de los ítems recibidos."""
    normalizados = []
    for item in items or []:
        try:
            producto_id = int(item.get("producto_id") or item.get("id_producto"))
            cantidad = int(item.get("cantidad"))
        except (TypeError, ValueError) as exc:
            raise ValidationError("Cada ítem requiere producto_id y cantidad válidos.") from exc
        if cantidad <= 0:
            raise ValidationError("La cantidad debe ser mayor que cero.")
        normalizados.append({"producto_id": producto_id, "cantidad": cantidad})
    return normalizados
