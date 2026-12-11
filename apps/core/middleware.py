"""Middleware de sesión y roles (equivalente a AuthInterceptor + RoleInterceptor)."""
from django.contrib import messages
from django.shortcuts import redirect
from django.urls import reverse

from apps.core.permissions import rol_usuario

RUTAS_PUBLICAS = (
    "/login/",
    "/register/",
    "/static/",
    "/media/",
    "/admin/",
    "/api/",
    "/favicon.ico",
    "/health/",
)

# Prefijos que exigen estar autenticado.
PREFIJOS_PROTEGIDOS = (
    "/dashboard/",
    "/catalogo/",
    "/productos/",
    "/compras/",
    "/ventas/",
    "/usuarios/",
    "/empleados/",
    "/reportes/",
    "/presupuestos/",
    "/flujo-caja/",
    "/integraciones/",
)

ROLES_POR_PREFIJO = {
    "/productos/": {"emprendedor", "empleado"},
    "/compras/": {"emprendedor", "empleado"},
    "/ventas/": {"emprendedor", "empleado"},
    "/usuarios/": {"emprendedor"},
    "/empleados/": {"emprendedor"},
    "/reportes/": {"emprendedor"},
    "/presupuestos/": {"emprendedor"},
    "/flujo-caja/": {"emprendedor"},
    "/integraciones/": {"emprendedor"},
}


class RolMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path_info
        if path.startswith(RUTAS_PUBLICAS) or path == "/":
            return self.get_response(request)

        if not path.startswith(PREFIJOS_PROTEGIDOS):
            return self.get_response(request)

        if not request.user.is_authenticated:
            messages.info(request, "Inicia sesión para continuar.")
            return redirect(f"{reverse('usuarios:login')}?next={path}")

        rol = rol_usuario(request.user)
        for prefijo, roles in ROLES_POR_PREFIJO.items():
            if path.startswith(prefijo) and rol not in roles:
                messages.error(request, "No tienes permisos para acceder a esa sección.")
                return redirect("core:dashboard")

        return self.get_response(request)
