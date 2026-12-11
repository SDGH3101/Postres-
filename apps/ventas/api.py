"""API REST de ventas y estadísticas rápidas."""
from datetime import date

from django.db.models import Sum
from django.http import HttpResponse
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.permissions import EsEmprendedor, LecturaAutenticadaEscrituraOperacion
from apps.reportes.services import FiltrosVenta, estadisticas_generales, ventas_filtradas
from apps.ventas.models import Venta
from apps.ventas.pdf import generar_comprobante_pdf, nombre_archivo
from apps.ventas.serializers import CambiarEstadoSerializer, VentaCreateSerializer, VentaSerializer
from apps.ventas.services import cambiar_estado, eliminar_venta


def _fecha(valor):
    try:
        return date.fromisoformat(valor) if valor else None
    except ValueError:
        return None


def filtros_desde_request(request) -> FiltrosVenta:
    p = request.query_params
    return FiltrosVenta(
        fecha_inicio=_fecha(p.get("fecha_inicio")),
        fecha_fin=_fecha(p.get("fecha_fin")),
        categoria=int(p["categoria"]) if p.get("categoria", "").isdigit() else None,
        empleado=int(p["empleado"]) if p.get("empleado", "").isdigit() else None,
        producto=int(p["producto"]) if p.get("producto", "").isdigit() else None,
        medio_pago=p.get("medio_pago") or None,
        estado=p.get("estado") or None,
        cliente=int(p["cliente"]) if p.get("cliente", "").isdigit() else None,
        buscar=(p.get("q") or "").strip() or None,
    )


class VentaViewSet(viewsets.ModelViewSet):
    permission_classes = [LecturaAutenticadaEscrituraOperacion]
    search_fields = [
        "empleado__usuario__nombre",
        "cliente__usuario__nombre",
        "cliente_nombre",
    ]
    ordering_fields = ["fecha", "total", "id_venta"]
    ordering = ["-fecha", "-id_venta"]

    def get_queryset(self):
        return ventas_filtradas(filtros_desde_request(self.request))

    def get_serializer_class(self):
        if self.action == "create":
            return VentaCreateSerializer
        if self.action == "cambiar_estado":
            return CambiarEstadoSerializer
        return VentaSerializer

    def destroy(self, request, *args, **kwargs):
        venta = self.get_object()
        eliminar_venta(venta)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"], url_path="cambiar-estado")
    def cambiar_estado(self, request, pk=None):
        venta = self.get_object()
        serializer = CambiarEstadoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        venta = cambiar_estado(venta, serializer.validated_data["estado"])
        return Response(VentaSerializer(venta, context={"request": request}).data)

    @action(detail=True, methods=["get"], url_path="comprobante")
    def comprobante(self, request, pk=None):
        """Descarga el comprobante PDF del pedido."""
        venta = self.get_object()
        respuesta = HttpResponse(
            generar_comprobante_pdf(venta), content_type="application/pdf"
        )
        respuesta["Content-Disposition"] = f'inline; filename="{nombre_archivo(venta)}"'
        return respuesta

    @action(detail=False, methods=["get"], url_path="resumen")
    def resumen(self, request):
        filtros = filtros_desde_request(request)
        qs = ventas_filtradas(filtros)
        total = qs.aggregate(t=Sum("total"))["t"] or 0
        return Response(
            {
                "numero_ventas": qs.count(),
                "total": total,
                "filtros": {
                    "fecha_inicio": filtros.fecha_inicio,
                    "fecha_fin": filtros.fecha_fin,
                    "estado": filtros.estado,
                    "medio_pago": filtros.medio_pago,
                    "empleado": filtros.empleado,
                    "categoria": filtros.categoria,
                    "producto": filtros.producto,
                },
            }
        )

    @action(detail=False, methods=["get"], url_path="estadisticas", permission_classes=[EsEmprendedor])
    def estadisticas(self, request):
        return Response(estadisticas_generales(filtros_desde_request(request)))
