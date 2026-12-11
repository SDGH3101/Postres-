"""API REST de finanzas: gastos, compras menores y presupuestos."""
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.permissions import EsEmprendedor, LecturaAutenticadaEscrituraOperacion
from apps.finanzas.models import ComprasMenores, Gasto, Presupuesto
from apps.finanzas.serializers import (
    ComprasMenoresSerializer,
    GastoSerializer,
    PresupuestoSerializer,
)
from apps.finanzas.services import emprendedor_para, presupuestos_con_avance, total_gastos


class _EmprendedorMixin:
    """Asigna automáticamente el emprendedor del usuario autenticado."""

    def perform_create(self, serializer):
        serializer.save(emprendedor=emprendedor_para(self.request.user))


class GastoViewSet(_EmprendedorMixin, viewsets.ModelViewSet):
    serializer_class = GastoSerializer
    permission_classes = [LecturaAutenticadaEscrituraOperacion]
    search_fields = ["descripcion", "categoria"]
    ordering_fields = ["fecha", "monto", "id_gasto"]
    ordering = ["-fecha", "-id_gasto"]

    def get_queryset(self):
        qs = Gasto.objects.select_related("emprendedor__usuario")
        p = self.request.query_params
        if p.get("desde"):
            qs = qs.filter(fecha__gte=p["desde"])
        if p.get("hasta"):
            qs = qs.filter(fecha__lte=p["hasta"])
        if p.get("categoria"):
            qs = qs.filter(categoria__iexact=p["categoria"])
        return qs


class ComprasMenoresViewSet(_EmprendedorMixin, viewsets.ModelViewSet):
    serializer_class = ComprasMenoresSerializer
    permission_classes = [LecturaAutenticadaEscrituraOperacion]
    search_fields = ["descripcion", "categoria_gasto", "categoria__nombre_categoria"]
    ordering_fields = ["fecha", "monto", "id_compra"]
    ordering = ["-fecha", "-id_compra"]

    def get_queryset(self):
        qs = ComprasMenores.objects.select_related("categoria", "emprendedor__usuario")
        p = self.request.query_params
        if p.get("desde"):
            qs = qs.filter(fecha__gte=p["desde"])
        if p.get("hasta"):
            qs = qs.filter(fecha__lte=p["hasta"])
        if p.get("categoria", "").isdigit():
            qs = qs.filter(categoria_id=p["categoria"])
        if p.get("categoria_gasto"):
            qs = qs.filter(categoria_gasto__iexact=p["categoria_gasto"])
        return qs


class PresupuestoViewSet(_EmprendedorMixin, viewsets.ModelViewSet):
    serializer_class = PresupuestoSerializer
    permission_classes = [EsEmprendedor]
    ordering_fields = ["tipo", "monto", "creado_en"]
    ordering = ["tipo", "-creado_en"]

    def get_queryset(self):
        return Presupuesto.objects.select_related("emprendedor__usuario")

    @action(detail=False, methods=["get"], url_path="resumen")
    def resumen(self, request):
        emprendedor = emprendedor_para(request.user)
        data = []
        for fila in presupuestos_con_avance(emprendedor):
            p = fila["presupuesto"]
            data.append(
                {
                    "id_presupuesto": p.pk,
                    "tipo": p.tipo,
                    "monto": p.monto,
                    "rango_inicio": fila["rango_inicio"],
                    "rango_fin": fila["rango_fin"],
                    "gasto_real": fila["gasto_real"],
                    "porcentaje": fila["porcentaje"],
                }
            )
        return Response({"presupuestos": data, "totales": total_gastos()})
