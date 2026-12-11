"""Integraciones externas: envío real de notificaciones por webhook HTTP.

Por defecto el modo es ``real``. La simulación solo se habilita de forma
explícita con ``NOTIFICACIONES_MODO=simulado``; si falta el webhook en modo
real se registra el fallo y se lanza ``ErrorServicioExterno`` (502 en la API).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
import uuid
from urllib.parse import urlparse

import requests
from django.conf import settings

from apps.core.exceptions import ErrorServicioExterno
from apps.integraciones.models import IntegracionLog, Notificacion

logger = logging.getLogger(__name__)

MODOS_NOTIFICACION = {"real", "simulado"}


def _resumen(data, limite: int = 500) -> str:
    return str(data)[:limite]


class NotificacionService:
    """Envía notificaciones salientes mediante un webhook HTTP configurado."""

    nombre = "notificaciones"

    def enviar(
        self,
        destinatario: str,
        mensaje: str,
        canal: str = Notificacion.CANAL_WHATSAPP,
    ) -> Notificacion:
        destinatario = str(destinatario or "").strip()
        mensaje = str(mensaje or "").strip()
        if not destinatario or not mensaje:
            raise ValueError("El destinatario y el mensaje son obligatorios.")
        if canal not in dict(Notificacion.CANALES):
            raise ValueError(f"Canal de notificación no válido: {canal}")

        referencia = f"MSG-{uuid.uuid4().hex[:10].upper()}"
        inicio = time.perf_counter()

        try:
            modo = self._modo()
            url = self._url_webhook() if modo == "real" else ""
        except ErrorServicioExterno as exc:
            self._registrar_error(
                url="",
                codigo=None,
                exc=exc,
                destinatario=destinatario,
                mensaje=mensaje,
                canal=canal,
                referencia=referencia,
                inicio=inicio,
            )

        if modo == "simulado":
            return self._simular(destinatario, mensaje, canal, referencia, inicio)

        return self._enviar_por_webhook(url, destinatario, mensaje, canal, referencia, inicio)

    # ------------------------------------------------------------------
    # Configuración
    # ------------------------------------------------------------------
    @staticmethod
    def _modo() -> str:
        modo = str(getattr(settings, "NOTIFICACIONES_MODO", "real") or "real").strip().lower()
        if modo not in MODOS_NOTIFICACION:
            raise ErrorServicioExterno(
                f"NOTIFICACIONES_MODO='{modo}' no es válido. Usa 'real' o 'simulado'."
            )
        return modo

    @staticmethod
    def _url_webhook() -> str:
        url = str(getattr(settings, "NOTIFICACIONES_WEBHOOK_URL", "") or "").strip()
        if not url:
            raise ErrorServicioExterno(
                "NOTIFICACIONES_WEBHOOK_URL no está configurada. Configúrala para enviar "
                "notificaciones reales o usa NOTIFICACIONES_MODO=simulado de forma explícita."
            )
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or any(c.isspace() for c in url):
            raise ErrorServicioExterno(
                "NOTIFICACIONES_WEBHOOK_URL no es válida. Debe ser una URL HTTP/HTTPS absoluta."
            )
        return url

    # ------------------------------------------------------------------
    # Envío
    # ------------------------------------------------------------------
    def _simular(self, destinatario, mensaje, canal, referencia, inicio) -> Notificacion:
        logger.info(
            "Notificación %s registrada en modo SIMULADO (explícito) para %s",
            referencia,
            destinatario,
        )
        self._log(
            endpoint="",
            estado=IntegracionLog.ESTADO_EXITO,
            codigo=None,
            inicio=inicio,
            resumen=f"{referencia} · NOTIFICACIONES_MODO=simulado (sin salida HTTP)",
        )
        return self._guardar(
            destinatario=destinatario,
            mensaje=mensaje,
            canal=canal,
            estado=Notificacion.ESTADO_SIMULADA,
            proveedor="simulado",
            referencia=referencia,
        )

    def _enviar_por_webhook(
        self, url, destinatario, mensaje, canal, referencia, inicio
    ) -> Notificacion:
        payload = {
            "canal": canal,
            "destinatario": destinatario,
            "mensaje": mensaje,
            "remitente": getattr(settings, "NOTIFICACIONES_REMITENTE", "Postres Mariangel"),
            "referencia": referencia,
        }
        # Se serializa antes de firmar para que el HMAC coincida con el cuerpo exacto enviado.
        cuerpo = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "PostresMariangel/1.0",
            "X-Notificacion-Referencia": referencia,
        }
        token = str(getattr(settings, "NOTIFICACIONES_WEBHOOK_TOKEN", "") or "").strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"
            firma = hmac.new(token.encode("utf-8"), cuerpo, hashlib.sha256).hexdigest()
            headers["X-Webhook-Signature"] = f"sha256={firma}"

        proveedor = urlparse(url).hostname or urlparse(url).netloc
        try:
            response = requests.post(
                url,
                data=cuerpo,
                headers=headers,
                timeout=settings.HTTP_TIMEOUT,
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            codigo = getattr(getattr(exc, "response", None), "status_code", None)
            self._registrar_error(
                url=url,
                codigo=codigo,
                exc=exc,
                destinatario=destinatario,
                mensaje=mensaje,
                canal=canal,
                referencia=referencia,
                inicio=inicio,
                proveedor=proveedor,
            )

        codigo_http = getattr(response, "status_code", None)
        self._log(
            endpoint=url,
            estado=IntegracionLog.ESTADO_EXITO,
            codigo=codigo_http,
            inicio=inicio,
            resumen=f"{referencia} · HTTP {codigo_http}",
        )
        logger.info(
            "Notificación %s enviada a %s vía %s (HTTP %s)",
            referencia,
            destinatario,
            proveedor,
            codigo_http,
        )
        return self._guardar(
            destinatario=destinatario,
            mensaje=mensaje,
            canal=canal,
            estado=Notificacion.ESTADO_ENVIADA,
            proveedor=proveedor,
            referencia=referencia,
        )

    # ------------------------------------------------------------------
    # Persistencia
    # ------------------------------------------------------------------
    @staticmethod
    def _guardar(*, destinatario, mensaje, canal, estado, proveedor, referencia) -> Notificacion:
        return Notificacion.objects.create(
            canal=canal,
            destinatario=destinatario,
            mensaje=mensaje,
            estado=estado,
            proveedor=proveedor,
            referencia=referencia,
        )

    def _log(
        self, *, endpoint, estado, codigo, inicio, resumen="", error=""
    ) -> IntegracionLog:
        return IntegracionLog.objects.create(
            servicio=self.nombre,
            endpoint=(endpoint or "")[:500],
            metodo="POST",
            estado=estado,
            codigo_http=codigo,
            duracion_ms=int((time.perf_counter() - inicio) * 1000),
            respuesta_resumen=_resumen(resumen),
            error=_resumen(error),
        )

    def _registrar_error(
        self,
        *,
        url,
        codigo,
        exc,
        destinatario,
        mensaje,
        canal,
        referencia,
        inicio,
        proveedor="webhook",
    ) -> None:
        mensaje_error = f"No se pudo enviar la notificación {referencia}: {exc}"
        logger.warning(
            "Fallo al enviar notificación %s a %s vía %s: %s",
            referencia,
            destinatario,
            proveedor,
            exc,
        )
        self._log(
            endpoint=url,
            estado=IntegracionLog.ESTADO_ERROR,
            codigo=codigo,
            inicio=inicio,
            resumen=referencia,
            error=mensaje_error,
        )
        self._guardar(
            destinatario=destinatario,
            mensaje=mensaje,
            canal=canal,
            estado=Notificacion.ESTADO_FALLIDA,
            proveedor=proveedor,
            referencia=referencia,
        )
        raise ErrorServicioExterno(mensaje_error) from exc
