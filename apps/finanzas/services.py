"""Servicios de finanzas: gastos, compras, ingresos y control de presupuesto.

Los saldos se calculan siempre a partir de los registros reales de la base de
datos (gastos + compras menores contra ingresos), de modo que cualquier tarjeta
o reporte que consulte estos servicios ve el valor actualizado.

Las escrituras se ejecutan dentro de ``transaction.atomic`` y bloquean los
presupuestos activos con ``select_for_update`` para evitar que dos registros
simultáneos calculen el mismo saldo disponible.
"""
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.core.exceptions import DatosInvalidosError
from apps.finanzas.models import ComprasMenores, Gasto, Presupuesto
from apps.usuarios.models import Emprendedor

CERO = Decimal("0.00")


def emprendedor_para(usuario) -> Emprendedor:
    emprendedor = getattr(usuario, "emprendedor", None)
    if emprendedor:
        return emprendedor
    emprendedor = Emprendedor.objects.select_related("usuario").order_by("pk").first()
    if not emprendedor:
        raise DatosInvalidosError(
            "No hay un emprendedor registrado. Ejecuta `python manage.py seed_datos`.",
            codigo="sin_emprendedor",
        )
    return emprendedor


def total_gastos() -> dict:
    gastos = Gasto.objects.aggregate(t=Sum("monto"))["t"] or CERO
    compras = ComprasMenores.objects.aggregate(t=Sum("monto"))["t"] or CERO
    return {"gastos": gastos, "compras": compras, "total": gastos + compras}


def resumen_presupuesto(emprendedor: Emprendedor, fecha=None) -> list[dict]:
    """Presupuestos activos con gasto real, saldo disponible y avance."""
    fecha = fecha or timezone.localdate()
    resultado = []
    presupuestos = Presupuesto.objects.filter(
        emprendedor=emprendedor, activo=True
    ).order_by("tipo", "-creado_en")
    for presupuesto in presupuestos:
        inicio, fin = presupuesto.rango_actual(fecha)
        gasto_real = presupuesto.gasto_real(fecha)
        porcentaje = presupuesto.porcentaje_usado(fecha)
        saldo = presupuesto.saldo_disponible(fecha)
        resultado.append(
            {
                "presupuesto": presupuesto,
                "rango_inicio": inicio,
                "rango_fin": fin,
                "gasto_real": gasto_real,
                "porcentaje": porcentaje,
                "saldo_disponible": saldo,
                "disponible": max(saldo, CERO),
                "excedido": saldo < 0,
            }
        )
    return resultado


def presupuestos_con_avance(emprendedor: Emprendedor) -> list[dict]:
    return resumen_presupuesto(emprendedor)


def _validar_monto(monto) -> Decimal:
    try:
        monto = Decimal(str(monto))
    except Exception as exc:  # noqa: BLE001
        raise DatosInvalidosError("El monto no es válido.", codigo="monto_invalido") from exc
    if monto <= 0:
        raise DatosInvalidosError(
            "El monto debe ser mayor que cero.", codigo="monto_invalido"
        )
    return monto


def _bloquear_presupuestos(emprendedor: Emprendedor):
    """Bloquea las filas de presupuesto activas durante la escritura financiera."""
    return list(
        Presupuesto.objects.select_for_update().filter(
            emprendedor=emprendedor, activo=True
        )
    )


def _advertencias_presupuesto(emprendedor: Emprendedor, fecha) -> list[str]:
    avisos = []
    for fila in resumen_presupuesto(emprendedor, fecha):
        if fila["excedido"]:
            avisos.append(
                f"El presupuesto {fila['presupuesto'].get_tipo_display().lower()} "
                f"quedó excedido por ${abs(fila['saldo_disponible']):,.0f}."
            )
        elif fila["porcentaje"] >= 90:
            avisos.append(
                f"El presupuesto {fila['presupuesto'].get_tipo_display().lower()} "
                f"está al {fila['porcentaje']}% (disponible ${fila['disponible']:,.0f})."
            )
    return avisos


@transaction.atomic
def registrar_gasto(
    *,
    emprendedor: Emprendedor,
    descripcion: str,
    categoria: str,
    fecha,
    monto,
) -> tuple[Gasto, list[str]]:
    """Crea un gasto y devuelve avisos del presupuesto afectado."""
    monto = _validar_monto(monto)
    _bloquear_presupuestos(emprendedor)
    gasto = Gasto.objects.create(
        descripcion=descripcion,
        categoria=categoria,
        fecha=fecha,
        monto=monto,
        presupuesto=CERO,
        emprendedor=emprendedor,
    )
    return gasto, _advertencias_presupuesto(emprendedor, fecha)


@transaction.atomic
def registrar_compra_menor(
    *,
    emprendedor: Emprendedor,
    descripcion: str,
    categoria_gasto: str,
    fecha,
    monto,
) -> tuple[ComprasMenores, list[str]]:
    """Crea un gasto operativo/menor y devuelve avisos del presupuesto."""
    monto = _validar_monto(monto)
    _bloquear_presupuestos(emprendedor)
    compra = ComprasMenores.objects.create(
        descripcion=descripcion,
        categoria_gasto=categoria_gasto,
        fecha=fecha,
        monto=monto,
        emprendedor=emprendedor,
    )
    return compra, _advertencias_presupuesto(emprendedor, fecha)


@transaction.atomic
def registrar_ingreso(*, fecha, monto, concepto: str) -> "Ingreso":
    """Registra un ingreso manual; el saldo de caja lo incluye de inmediato."""
    from apps.ventas.models import Ingreso

    monto = _validar_monto(monto)
    if fecha and fecha > timezone.localdate():
        raise DatosInvalidosError(
            "La fecha del ingreso no puede ser futura.", codigo="fecha_invalida"
        )
    return Ingreso.objects.create(fecha=fecha, monto=monto, concepto=concepto)


def saldo_caja() -> dict:
    """Delegado de reportes para reutilizar el mismo cálculo en finanzas."""
    from apps.reportes.services import saldo_real_caja

    return saldo_real_caja()
