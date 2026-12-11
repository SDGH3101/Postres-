"""Bitácora de integraciones y notificaciones salientes."""
from django.db import models


class IntegracionLog(models.Model):
    ESTADO_EXITO = "exito"
    ESTADO_ERROR = "error"
    ESTADOS = [(ESTADO_EXITO, "Éxito"), (ESTADO_ERROR, "Error")]

    servicio = models.CharField(max_length=80, db_index=True)
    endpoint = models.URLField(max_length=500, blank=True)
    metodo = models.CharField(max_length=10, default="GET")
    estado = models.CharField(max_length=10, choices=ESTADOS, default=ESTADO_EXITO, db_index=True)
    codigo_http = models.PositiveSmallIntegerField(null=True, blank=True)
    duracion_ms = models.PositiveIntegerField(default=0)
    respuesta_resumen = models.TextField(blank=True, default="")
    error = models.TextField(blank=True, default="")
    creado_en = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "integracion_log"
        verbose_name = "log de integración"
        verbose_name_plural = "logs de integración"
        ordering = ["-creado_en"]

    def __str__(self) -> str:
        return f"{self.servicio} [{self.estado}] {self.creado_en:%Y-%m-%d %H:%M}"


class Notificacion(models.Model):
    CANAL_WHATSAPP = "whatsapp"
    CANAL_EMAIL = "email"
    CANAL_SMS = "sms"
    CANALES = [
        (CANAL_WHATSAPP, "WhatsApp"),
        (CANAL_EMAIL, "Correo electrónico"),
        (CANAL_SMS, "SMS"),
    ]
    ESTADO_ENVIADA = "enviada"
    ESTADO_FALLIDA = "fallida"
    ESTADO_SIMULADA = "simulada"
    ESTADOS = [
        (ESTADO_ENVIADA, "Enviada"),
        (ESTADO_FALLIDA, "Fallida"),
        (ESTADO_SIMULADA, "Simulada"),
    ]

    canal = models.CharField(max_length=20, choices=CANALES, default=CANAL_WHATSAPP)
    destinatario = models.CharField(max_length=150)
    mensaje = models.TextField()
    estado = models.CharField(max_length=20, choices=ESTADOS, default=ESTADO_SIMULADA, db_index=True)
    proveedor = models.CharField(max_length=80, default="simulado")
    referencia = models.CharField(max_length=100, blank=True, default="")
    creado_en = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "notificacion"
        verbose_name = "notificación"
        verbose_name_plural = "notificaciones"
        ordering = ["-creado_en"]

    def __str__(self) -> str:
        return f"{self.canal} -> {self.destinatario} ({self.estado})"
