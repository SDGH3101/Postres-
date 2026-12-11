"""Métricas del panel principal (port de DashboardService de Java)."""
from decimal import Decimal

from django.db.models import Avg, Count, Sum
from django.db.models.functions import TruncMonth

from apps.catalogo.models import Producto
from apps.finanzas.models import ComprasMenores, Gasto
from apps.usuarios.models import Usuario
from apps.ventas.models import Ingreso, Venta

CERO = Decimal("0.00")


def metricas_dashboard() -> dict:
    ventas = Venta.objects.select_related("empleado__usuario").prefetch_related("detalles__producto")
    ingresos = Ingreso.objects.aggregate(t=Sum("monto"))["t"] or CERO
    gastos = (Gasto.objects.aggregate(t=Sum("monto"))["t"] or CERO) + (
        ComprasMenores.objects.aggregate(t=Sum("monto"))["t"] or CERO
    )

    ventas_mes = list(
        ventas.annotate(mes=TruncMonth("fecha"))
        .values("mes")
        .annotate(
            total_ventas=Count("id_venta"),
            ingresos_mes=Sum("total"),
            ticket_promedio=Avg("total"),
        )
        .order_by("mes")
    )
    for fila in ventas_mes:
        fila["mes_label"] = fila["mes"].strftime("%m-%Y") if fila["mes"] else ""

    mas_vendidos = list(
        Producto.objects.annotate(
            veces=Count("detalles_venta"),
            ingresos_generados=Sum("detalles_venta__subtotal"),
        )
        .filter(veces__gt=0)
        .order_by("-veces", "-ingresos_generados")[:5]
    )

    return {
        "total_productos": Producto.objects.count(),
        "total_usuarios": Usuario.objects.count(),
        "ventas_recientes": list(ventas.order_by("-fecha", "-id_venta")[:5]),
        "total_ingresos": ingresos,
        "total_gastos": gastos,
        "saldo": ingresos - gastos,
        "ventas_mes": ventas_mes,
        "mas_vendidos": mas_vendidos,
        "stock_bajo": Producto.stock_bajo().count(),
        "por_vencer": Producto.por_vencer(3).count(),
        "vencidos": Producto.vencidos().count(),
    }
