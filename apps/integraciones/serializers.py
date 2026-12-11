"""Serializers de integraciones externas."""
from rest_framework import serializers

from apps.integraciones.models import IntegracionLog, Notificacion


class IntegracionLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = IntegracionLog
        fields = [
            "id",
            "servicio",
            "endpoint",
            "metodo",
            "estado",
            "codigo_http",
            "duracion_ms",
            "respuesta_resumen",
            "error",
            "creado_en",
        ]


class NotificacionSerializer(serializers.ModelSerializer):
    estado_display = serializers.CharField(source="get_estado_display", read_only=True)
    canal_display = serializers.CharField(source="get_canal_display", read_only=True)

    class Meta:
        model = Notificacion
        fields = [
            "id",
            "canal",
            "canal_display",
            "destinatario",
            "mensaje",
            "estado",
            "estado_display",
            "proveedor",
            "referencia",
            "creado_en",
        ]
        read_only_fields = ["estado", "proveedor", "referencia", "creado_en"]

    def validate_destinatario(self, value):
        if not (value or "").strip():
            raise serializers.ValidationError("El destinatario es obligatorio.")
        return value.strip()

    def validate_mensaje(self, value):
        if not (value or "").strip():
            raise serializers.ValidationError("El mensaje es obligatorio.")
        return value.strip()

    def create(self, validated_data):
        from apps.integraciones.services import NotificacionService

        return NotificacionService().enviar(
            destinatario=validated_data["destinatario"],
            mensaje=validated_data["mensaje"],
            canal=validated_data.get("canal", Notificacion.CANAL_WHATSAPP),
        )
