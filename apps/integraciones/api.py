"""API REST de integraciones externas: notificaciones y bitácora."""
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.core.permissions import EsEmprendedor
from apps.integraciones.models import IntegracionLog, Notificacion
from apps.integraciones.serializers import IntegracionLogSerializer, NotificacionSerializer
from apps.integraciones.services import NotificacionService


class IntegracionLogViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = IntegracionLog.objects.all()
    serializer_class = IntegracionLogSerializer
    permission_classes = [EsEmprendedor]
    ordering = ["-creado_en"]

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if p.get("servicio"):
            qs = qs.filter(servicio=p["servicio"])
        if p.get("estado"):
            qs = qs.filter(estado=p["estado"])
        return qs


class NotificacionViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    queryset = Notificacion.objects.all()
    serializer_class = NotificacionSerializer
    permission_classes = [EsEmprendedor]
    ordering = ["-creado_en"]

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if p.get("canal"):
            qs = qs.filter(canal=p["canal"])
        if p.get("estado"):
            qs = qs.filter(estado=p["estado"])
        return qs

    def perform_create(self, serializer):
        # El serializer.create ya delega en NotificacionService (HTTP real o simulación explícita).
        serializer.save()


@api_view(["POST"])
@permission_classes([EsEmprendedor])
def notificar(request):
    serializer = NotificacionSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    notificacion = NotificacionService().enviar(
        destinatario=serializer.validated_data["destinatario"],
        mensaje=serializer.validated_data["mensaje"],
        canal=serializer.validated_data.get("canal", Notificacion.CANAL_WHATSAPP),
    )
    return Response(NotificacionSerializer(notificacion).data, status=status.HTTP_201_CREATED)
