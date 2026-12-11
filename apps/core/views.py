"""Vistas del panel principal, salud del servicio y errores."""
import logging

from django.contrib.auth.decorators import login_required
from django.db import connection
from django.db.models import Sum
from django.http import JsonResponse
from django.shortcuts import render

from apps.catalogo.models import Categoria, Producto
from apps.core.exceptions import ReglaNegocioError
from apps.core.services import metricas_dashboard
from apps.finanzas.services import emprendedor_para, resumen_presupuesto
from apps.reportes.services import FiltrosVenta, calcular_kpis, productos_mas_vendidos
from apps.ventas.models import Venta

logger = logging.getLogger(__name__)


@login_required
def dashboard(request):
    usuario = request.user
    rol = getattr(usuario, "rol", "sin_rol")

    if rol == "cliente":
        compras = (
            Venta.objects.filter(cliente__usuario=usuario)
            .prefetch_related("detalles__producto")
            .order_by("-fecha", "-id_venta")
        )
        return render(
            request,
            "dashboard/cliente.html",
            {
                "productos": Producto.disponibles().select_related("categoria").prefetch_related("imagenes").order_by("descripcion"),
                "categorias": Categoria.objects.all(),
                "compras": compras[:10],
                "total_comprado": compras.aggregate(t=Sum("total"))["t"] or 0,
                "numero_compras": compras.count(),
            },
        )

    metricas = metricas_dashboard()
    kpis = calcular_kpis()
    try:
        presupuestos = resumen_presupuesto(emprendedor_para(usuario))
    except ReglaNegocioError:
        presupuestos = []
    return render(
        request,
        "dashboard/index.html",
        {
            **metricas,
            "kpis": kpis,
            "presupuestos": presupuestos,
            "top_productos": productos_mas_vendidos(FiltrosVenta(), limite=5),
            "rol": rol,
        },
    )


def health(request):
    """Endpoint de salud (sin autenticación) para monitoreo y despliegue."""
    estado_db = "ok"
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception as exc:  # noqa: BLE001
        estado_db = f"error: {exc}"
        logger.error("Healthcheck de base de datos falló: %s", exc)
    codigo = 200 if estado_db == "ok" else 503
    return JsonResponse(
        {
            "estado": "ok" if codigo == 200 else "degradado",
            "base_datos": estado_db,
            "version": "1.0.0",
            "servicio": "postres-mariangel-django",
        },
        status=codigo,
    )


def error_403(request, exception=None):
    return render(request, "errores/403.html", status=403)


def error_404(request, exception=None):
    return render(request, "errores/404.html", status=404)


def error_500(request):
    return render(request, "errores/500.html", status=500)
