"""API REST del tablero de reportes y estadísticas."""
from datetime import date

from django.http import HttpResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.core.permissions import EsEmprendedor
from apps.reportes.services import (
    FiltrosVenta,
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


def _fecha(valor):
    try:
        return date.fromisoformat(valor) if valor else None
    except (TypeError, ValueError):
        return None


def _entero(valor):
    return int(valor) if str(valor or "").isdigit() else None


def filtros_desde_request(request) -> FiltrosVenta:
    p = request.query_params
    return FiltrosVenta(
        fecha_inicio=_fecha(p.get("fecha_inicio")),
        fecha_fin=_fecha(p.get("fecha_fin")),
        categoria=_entero(p.get("categoria")),
        empleado=_entero(p.get("empleado")),
        producto=_entero(p.get("producto")),
        cliente=_entero(p.get("cliente")),
        medio_pago=p.get("medio_pago") or None,
        estado=p.get("estado") or None,
        buscar=(p.get("q") or "").strip() or None,
    )


def _periodo(request) -> str:
    periodo = request.query_params.get("periodo") or "mensual"
    return periodo if periodo in ("diario", "semanal", "mensual", "anual") else "mensual"


def _filtros_dict(filtros: FiltrosVenta) -> dict:
    return {
        "fecha_inicio": filtros.fecha_inicio,
        "fecha_fin": filtros.fecha_fin,
        "categoria": filtros.categoria,
        "empleado": filtros.empleado,
        "producto": filtros.producto,
        "cliente": filtros.cliente,
        "medio_pago": filtros.medio_pago,
        "estado": filtros.estado,
        "buscar": filtros.buscar,
    }


@api_view(["GET"])
@permission_classes([EsEmprendedor])
def kpis(request):
    filtros = filtros_desde_request(request)
    return Response({"filtros": _filtros_dict(filtros), "kpis": calcular_kpis(filtros)})


@api_view(["GET"])
@permission_classes([EsEmprendedor])
def estadisticas(request):
    filtros = filtros_desde_request(request)
    data = estadisticas_generales(filtros)
    data["filtros"] = _filtros_dict(filtros)
    return Response(data)


@api_view(["GET"])
@permission_classes([EsEmprendedor])
def periodos(request):
    filtros = filtros_desde_request(request)
    return Response(
        {"periodo": _periodo(request), "resultados": ventas_por_periodo(_periodo(request), filtros)}
    )


@api_view(["GET"])
@permission_classes([EsEmprendedor])
def mas_vendidos(request):
    filtros = filtros_desde_request(request)
    limite = min(max(_entero(request.query_params.get("limite")) or 10, 1), 100)
    return Response(productos_mas_vendidos(filtros, limite=limite))


@api_view(["GET"])
@permission_classes([EsEmprendedor])
def por_categoria(request):
    return Response(ventas_por_categoria(filtros_desde_request(request)))


@api_view(["GET"])
@permission_classes([EsEmprendedor])
def por_empleado(request):
    return Response(ventas_por_empleado(filtros_desde_request(request)))


@api_view(["GET"])
@permission_classes([EsEmprendedor])
def gastos_categoria(request):
    return Response(gastos_por_categoria(filtros_desde_request(request)))


@api_view(["GET"])
@permission_classes([EsEmprendedor])
def balance(request):
    filtros = filtros_desde_request(request)
    return Response(balance_ventas_gastos(_periodo(request), filtros))


@api_view(["GET"])
@permission_classes([EsEmprendedor])
def caja(request):
    filtros = filtros_desde_request(request)
    return Response(
        {
            "saldo": saldo_real_caja(),
            "movimientos": flujo_caja(_periodo(request), filtros.fecha_inicio, filtros.fecha_fin),
        }
    )


@api_view(["GET"])
@permission_classes([EsEmprendedor])
def sin_rotacion(request):
    return Response(
        [
            {
                "id_producto": p.pk,
                "descripcion": p.descripcion,
                "precio": p.precio,
                "stock": p.stock,
            }
            for p in productos_sin_rotacion()
        ]
    )


@api_view(["GET"])
@permission_classes([EsEmprendedor])
def detalle_ventas(request):
    filtros = filtros_desde_request(request)
    return Response({"filtros": _filtros_dict(filtros), "resultados": ventas_detalladas(filtros)})


@api_view(["GET"])
@permission_classes([EsEmprendedor])
def exportar_csv(request):
    filtros = filtros_desde_request(request)
    response = HttpResponse(
        exportar_ventas_csv(filtros), content_type="text/csv; charset=utf-8"
    )
    response["Content-Disposition"] = 'attachment; filename="ventas_postres_mariangel.csv"'
    return response


@api_view(["GET"])
@permission_classes([EsEmprendedor])
def exportar_excel(request):
    filtros = filtros_desde_request(request)
    response = HttpResponse(
        exportar_ventas_excel(filtros),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="ventas_postres_mariangel.xlsx"'
    return response
