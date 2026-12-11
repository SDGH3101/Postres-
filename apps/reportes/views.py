"""Vistas web del tablero de reportes, estadísticas y exportaciones."""
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from apps.catalogo.models import Producto
from apps.core.permissions import rol_requerido
from apps.finanzas.models import ComprasMenores, Gasto
from apps.reportes.forms import filtros_desde_get, rango_texto
from apps.reportes.services import (
    balance_ventas_gastos,
    calcular_kpis,
    estadisticas_generales,
    exportar_ventas_csv,
    exportar_ventas_excel,
    flujo_caja,
    gastos_por_categoria,
    productos_mas_vendidos,
    productos_sin_rotacion,
    saldo_real_caja,
    ventas_detalladas,
    ventas_por_categoria,
    ventas_por_empleado,
    ventas_por_periodo,
)
from apps.usuarios.models import Cliente, Empleado


@rol_requerido("emprendedor")
def reportes_index(request):
    filtros, form, periodo = filtros_desde_get(request.GET)
    kpis = calcular_kpis(filtros)
    estadisticas = estadisticas_generales(filtros)

    contexto = {
        "form": form,
        "periodo": periodo,
        "filtros": filtros,
        "kpis": kpis,
        "estadisticas": estadisticas,
        "ventas_por_periodo": ventas_por_periodo(periodo, filtros),
        "balance": balance_ventas_gastos(periodo, filtros),
        "gastos_por_categoria": gastos_por_categoria(filtros),
        "ventas_por_categoria": ventas_por_categoria(filtros),
        "ventas_por_empleado": ventas_por_empleado(filtros),
        "productos_mas_vendidos": productos_mas_vendidos(filtros, limite=10),
        "productos_sin_rotacion": productos_sin_rotacion(),
        "ventas": ventas_detalladas(filtros)[:200],
        "saldo": saldo_real_caja(),
        "flujo": flujo_caja(periodo, filtros.fecha_inicio, filtros.fecha_fin),
        "rango_texto": rango_texto(filtros.fecha_inicio, filtros.fecha_fin),
        "generado_en": timezone.localtime(),
        "empleados_filtro": Empleado.objects.select_related("usuario").all(),
        "productos_filtro": Producto.objects.order_by("descripcion"),
        "clientes_filtro": Cliente.objects.select_related("usuario").all(),
        "total_gastos_registros": Gasto.objects.count() + ComprasMenores.objects.count(),
    }
    return render(request, "reportes/index.html", contexto)


@rol_requerido("emprendedor")
def reportes_csv(request):
    filtros, _, _ = filtros_desde_get(request.GET)
    contenido = exportar_ventas_csv(filtros)
    response = HttpResponse(contenido, content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="ventas_postres_mariangel.csv"'
    return response


@rol_requerido("emprendedor")
def reportes_excel(request):
    filtros, _, _ = filtros_desde_get(request.GET)
    contenido = exportar_ventas_excel(filtros)
    response = HttpResponse(
        contenido,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="ventas_postres_mariangel.xlsx"'
    return response


@rol_requerido("emprendedor")
def reportes_imprimir(request):
    """Versión imprimible (HTML) del reporte de ventas filtrado."""
    filtros, form, periodo = filtros_desde_get(request.GET)
    return render(
        request,
        "reportes/imprimir.html",
        {
            "filtros": filtros,
            "periodo": periodo,
            "rango_texto": rango_texto(filtros.fecha_inicio, filtros.fecha_fin),
            "kpis": calcular_kpis(filtros),
            "ventas": ventas_detalladas(filtros),
            "generado_en": timezone.localtime(),
        },
    )
