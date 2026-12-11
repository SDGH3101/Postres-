"""Excepciones de negocio y manejador global de errores para la API."""
import logging

from django.core.exceptions import ObjectDoesNotExist, ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import APIException, PermissionDenied
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger(__name__)


class ReglaNegocioError(Exception):
    """Error controlado de una regla de negocio (stock, permisos, estados, etc.)."""

    codigo = "regla_negocio"

    def __init__(self, mensaje: str, codigo: str | None = None):
        self.mensaje = mensaje
        if codigo:
            self.codigo = codigo
        super().__init__(mensaje)


class StockInsuficienteError(ReglaNegocioError):
    codigo = "stock_insuficiente"


class ProductoVencidoError(ReglaNegocioError):
    codigo = "producto_vencido"


class DatosInvalidosError(ReglaNegocioError):
    codigo = "datos_invalidos"


def _detalles_validation_error(exc: DjangoValidationError):
    if hasattr(exc, "message_dict"):
        return {campo: [str(m) for m in mensajes] for campo, mensajes in exc.message_dict.items()}
    return {"__all__": [str(m) for m in exc.messages]}


def manejador_excepciones_api(exc, context):
    """Devuelve siempre un JSON homogéneo: codigo, mensaje y detalles."""
    if isinstance(exc, ReglaNegocioError):
        return Response(
            {"error": True, "codigo": exc.codigo, "mensaje": exc.mensaje, "detalles": None},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if isinstance(exc, DjangoValidationError):
        return Response(
            {
                "error": True,
                "codigo": "validacion",
                "mensaje": "Los datos enviados no son válidos.",
                "detalles": _detalles_validation_error(exc),
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    if isinstance(exc, IntegrityError):
        logger.warning("Violación de integridad en API: %s", exc)
        return Response(
            {
                "error": True,
                "codigo": "conflicto_integridad",
                "mensaje": "La operación entra en conflicto con datos existentes o relacionados.",
                "detalles": None,
            },
            status=status.HTTP_409_CONFLICT,
        )

    if isinstance(exc, (ObjectDoesNotExist, Http404)):
        return Response(
            {"error": True, "codigo": "no_encontrado", "mensaje": "El recurso solicitado no existe.", "detalles": None},
            status=status.HTTP_404_NOT_FOUND,
        )

    if isinstance(exc, PermissionDenied):
        return Response(
            {
                "error": True,
                "codigo": "permiso_denegado",
                "mensaje": "No tienes permisos para realizar esta acción.",
                "detalles": None,
            },
            status=status.HTTP_403_FORBIDDEN,
        )

    response = drf_exception_handler(exc, context)
    if response is not None:
        detalle = response.data
        mensaje = "Error en la solicitud."
        if isinstance(detalle, dict) and "detail" in detalle:
            mensaje = str(detalle["detail"])
        elif isinstance(detalle, dict):
            mensaje = "Los datos enviados no son válidos."
        elif isinstance(detalle, list):
            mensaje = " ".join(str(d) for d in detalle)
        response.data = {
            "error": True,
            "codigo": getattr(exc, "default_code", "error_api"),
            "mensaje": mensaje,
            "detalles": detalle,
        }
        return response

    logger.exception("Error no controlado en la API")
    return Response(
        {
            "error": True,
            "codigo": "error_interno",
            "mensaje": "Ocurrió un error interno. Contacta al administrador.",
            "detalles": None,
        },
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )


class ErrorServicioExterno(APIException):
    status_code = status.HTTP_502_BAD_GATEWAY
    default_detail = "El servicio externo no está disponible en este momento."
    default_code = "servicio_externo_no_disponible"
