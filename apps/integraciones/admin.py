"""Registro de integraciones en el admin."""
from django.contrib import admin

from apps.integraciones.models import IntegracionLog, Notificacion


@admin.register(IntegracionLog)
class IntegracionLogAdmin(admin.ModelAdmin):
    list_display = ("servicio", "metodo", "estado", "codigo_http", "duracion_ms", "creado_en")
    list_filter = ("servicio", "estado")
    search_fields = ("endpoint", "respuesta_resumen", "error")
    date_hierarchy = "creado_en"


@admin.register(Notificacion)
class NotificacionAdmin(admin.ModelAdmin):
    list_display = ("canal", "destinatario", "estado", "proveedor", "creado_en")
    list_filter = ("canal", "estado")
    search_fields = ("destinatario", "mensaje", "referencia")
    date_hierarchy = "creado_en"
