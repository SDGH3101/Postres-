"""Variables de sesión disponibles en todas las plantillas."""
from apps.core.permissions import rol_usuario


def sesion(request):
    usuario = request.user if getattr(request, "user", None) and request.user.is_authenticated else None
    rol = rol_usuario(usuario)
    return {
        "usuario_sesion": usuario,
        "rol_sesion": rol,
        "es_emprendedor": rol == "emprendedor",
        "es_empleado": rol == "empleado",
        "es_cliente": rol == "cliente",
        "puede_operar": rol in {"emprendedor", "empleado"},
    }
