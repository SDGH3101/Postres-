"""Mapea categorías de gasto heredadas a las categorías del negocio de repostería.

- ``Gasto.categoria`` pasa de texto libre a las nuevas opciones.
- ``ComprasMenores.categoria_gasto`` se rellena a partir de la categoría de
  catálogo histórica (o la categoría por defecto).
"""
import unicodedata

from django.db import migrations

NOMINA = "Nómina / Pagos de nómina"
SERVICIOS = "Servicios públicos (luz, agua, gas, internet)"
INSUMOS = "Insumos y materia prima de repostería"
EMPAQUES = "Empaques, cajas y desechables"
MANTENIMIENTO = "Mantenimiento y utensilios / equipos"
TRANSPORTE = "Transporte, domicilios y logística"
LIMPIEZA = "Limpieza y desinfección"
MARKETING = "Marketing, publicidad y empaque promocional"
OPERATIVOS = "Gastos operativos / menores varios"

MAPA_GASTO = {
    "nomina": NOMINA,
    "sueldos": NOMINA,
    "salarios": NOMINA,
    "servicios": SERVICIOS,
    "servicos": SERVICIOS,
    "servicio": SERVICIOS,
    "arriendo": OPERATIVOS,
    "alquiler": OPERATIVOS,
    "insumos": INSUMOS,
    "materia prima": INSUMOS,
    "empaques": EMPAQUES,
    "empaque": EMPAQUES,
    "cajas": EMPAQUES,
    "mantenimiento": MANTENIMIENTO,
    "equipos": MANTENIMIENTO,
    "utensilios": MANTENIMIENTO,
    "logistica": TRANSPORTE,
    "transporte": TRANSPORTE,
    "domicilios": TRANSPORTE,
    "aseo": LIMPIEZA,
    "limpieza": LIMPIEZA,
    "desinfeccion": LIMPIEZA,
    "marketing": MARKETING,
    "publicidad": MARKETING,
}


def _clave(valor):
    texto = unicodedata.normalize("NFKD", (valor or "").strip().lower())
    return "".join(c for c in texto if not unicodedata.combining(c))


def normalizar(apps, schema_editor):
    Gasto = apps.get_model("finanzas", "Gasto")
    ComprasMenores = apps.get_model("finanzas", "ComprasMenores")

    for gasto in Gasto.objects.all().only("id_gasto", "categoria"):
        gasto.categoria = MAPA_GASTO.get(_clave(gasto.categoria), OPERATIVOS)
        gasto.save(update_fields=["categoria"])

    for compra in ComprasMenores.objects.select_related("categoria"):
        nombre = compra.categoria.nombre_categoria if compra.categoria_id else ""
        # Todos los catálogos existentes son insumos de repostería; el resto va
        # a la categoría operativa por defecto.
        compra.categoria_gasto = INSUMOS if nombre else OPERATIVOS
        compra.save(update_fields=["categoria_gasto"])


def revertir(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("catalogo", "0004_normalizar_unidades_ingrediente"),
        ("finanzas", "0003_comprasmenores_categoria_gasto_and_more"),
    ]

    operations = [
        migrations.RunPython(normalizar, revertir),
    ]
