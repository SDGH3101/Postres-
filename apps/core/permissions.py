"""Permisos web y de DRF basados en el rol derivado de los perfiles."""
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect
from rest_framework.permissions import BasePermission, SAFE_METHODS


def rol_usuario(user) -> str | None:
    if not user or not getattr(user, "is_authenticated", False):
        return None
    return getattr(user, "rol", None)


def rol_requerido(*roles):
    """Decorador para vistas web: exige sesión y uno de los roles indicados."""

    def decorador(vista):
        @login_required
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if rol_usuario(request.user) not in roles:
                messages.error(request, "No tienes permisos para acceder a esa sección.")
                return redirect("core:dashboard")
            return vista(request, *args, **kwargs)

        return envoltura

    return decorador


class EsAutenticado(BasePermission):
    message = "Debes iniciar sesión para acceder a este recurso."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)


class EsEmprendedor(BasePermission):
    message = "Esta operación está reservada al emprendedor (administrador)."

    def has_permission(self, request, view):
        return rol_usuario(request.user) == "emprendedor"


class EsEmpleadoOEmprendedor(BasePermission):
    message = "Esta operación requiere rol de empleado o emprendedor."

    def has_permission(self, request, view):
        return rol_usuario(request.user) in {"empleado", "emprendedor"}


class LecturaAutenticadaEscrituraEmprendedor(BasePermission):
    """Catálogos: cualquier usuario autenticado lee; solo el emprendedor escribe."""

    message = "Solo el emprendedor puede modificar el catálogo."

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        return rol_usuario(request.user) == "emprendedor"


class LecturaAutenticadaEscrituraOperacion(BasePermission):
    """Productos/ventas: lee cualquier autenticado; escribe empleado o emprendedor."""

    message = "Solo empleados o el emprendedor pueden registrar esta operación."

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        return rol_usuario(request.user) in {"empleado", "emprendedor"}


class EsDuenoOEmprendedor(BasePermission):
    """Permite al usuario editar su propio perfil; el emprendedor puede gestionar todos."""

    message = "Solo puedes modificar tu propia cuenta."

    def has_object_permission(self, request, view, obj):
        if rol_usuario(request.user) == "emprendedor":
            return True
        propietario_id = getattr(obj, "pk", None) or getattr(obj, "usuario_id", None)
        return propietario_id == request.user.pk
