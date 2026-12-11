"""Vistas web de integraciones: notificaciones y bitácora."""
from urllib.parse import urlparse

from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from apps.core.exceptions import ErrorServicioExterno
from apps.core.permissions import rol_requerido
from apps.integraciones.models import IntegracionLog, Notificacion
from apps.integraciones.services import NotificacionService


def _contexto_index():
    """Contexto compartido por la vista normal y por el fallo HTTP 502."""
    webhook = str(getattr(settings, "NOTIFICACIONES_WEBHOOK_URL", "") or "").strip()
    return {
        "logs": IntegracionLog.objects.all()[:20],
        "notificaciones": Notificacion.objects.all()[:20],
        "total_logs": IntegracionLog.objects.count(),
        "total_notificaciones": Notificacion.objects.count(),
        "notificaciones_modo": str(
            getattr(settings, "NOTIFICACIONES_MODO", "real") or "real"
        ).strip().lower(),
        "webhook_configurado": bool(webhook),
        "webhook_host": urlparse(webhook).netloc if webhook else "",
    }


@rol_requerido("emprendedor")
def integraciones_index(request):
    return render(request, "integraciones/index.html", _contexto_index())


@rol_requerido("emprendedor")
@require_POST
def enviar_notificacion(request):
    destinatario = (request.POST.get("destinatario") or "").strip()
    mensaje = (request.POST.get("mensaje") or "").strip()
    canal = request.POST.get("canal") or Notificacion.CANAL_WHATSAPP
    if not destinatario or not mensaje:
        messages.error(request, "El destinatario y el mensaje son obligatorios.")
        return redirect("integraciones:index")

    try:
        notificacion = NotificacionService().enviar(destinatario, mensaje, canal)
    except ErrorServicioExterno as exc:
        # Configuración inválida o fallo de red: no se finge éxito; la UI devuelve 502.
        messages.error(request, f"No se pudo enviar la notificación: {exc}")
        return render(request, "integraciones/index.html", _contexto_index(), status=502)
    except ValueError as exc:
        messages.error(request, str(exc))
        return redirect("integraciones:index")

    messages.success(
        request,
        f"Notificación registrada ({notificacion.get_estado_display()}). "
        f"Referencia: {notificacion.referencia}.",
    )
    return redirect("integraciones:index")
