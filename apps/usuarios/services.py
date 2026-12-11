"""Lógica de registro y gestión de usuarios/perfiles (port de AuthService/UsuarioService)."""
from datetime import date

from django.contrib.auth import authenticate
from django.db import transaction
from django.db.models import Avg, Count, Q, Sum
from django.utils import timezone

from apps.core.exceptions import DatosInvalidosError, ReglaNegocioError
from apps.usuarios.models import Cliente, Empleado, Emprendedor, Usuario


def autenticar(correo: str, password: str) -> Usuario | None:
    if not correo or not password:
        return None
    return authenticate(username=correo.strip().lower(), password=password)


ROLES_CREACION = ("empleado", "cliente")


@transaction.atomic
def crear_usuario_con_rol(
    *, nombre: str, correo: str, fecha_nacimiento: date | None, password: str, rol: str
) -> Usuario:
    if rol not in ROLES_CREACION:
        raise DatosInvalidosError(
            "Rol no permitido. Solo se pueden crear usuarios empleado o cliente.",
            codigo="rol_invalido",
        )
    correo = (correo or "").strip().lower()
    if Usuario.objects.filter(correo=correo).exists():
        raise DatosInvalidosError("Ese correo ya está registrado.", codigo="correo_duplicado")
    usuario = Usuario.objects.create_user(
        correo=correo,
        nombre=nombre,
        password=password,
        fecha_nacimiento=fecha_nacimiento,
        registro=timezone.localdate(),
    )
    if rol == "emprendedor":
        Emprendedor.objects.create(usuario=usuario, descripcion="Postres Mariangel")
    elif rol == "empleado":
        Empleado.objects.create(usuario=usuario, cargo="Empleado", salario=0, horas_trabajadas=0)
    else:
        Cliente.objects.create(usuario=usuario)
    return usuario


@transaction.atomic
def crear_empleado(
    *, nombre, correo, fecha_nacimiento, password, cargo, salario, horas_trabajadas
) -> Empleado:
    usuario = crear_usuario_con_rol(
        nombre=nombre,
        correo=correo,
        fecha_nacimiento=fecha_nacimiento,
        password=password,
        rol="empleado",
    )
    empleado = usuario.empleado
    empleado.cargo = cargo
    empleado.salario = salario
    empleado.horas_trabajadas = horas_trabajadas
    empleado.save()
    return empleado


@transaction.atomic
def actualizar_empleado(empleado: Empleado, *, nombre, correo, fecha_nacimiento, password, cargo, salario, horas):
    usuario = empleado.usuario
    correo = (correo or "").strip().lower()
    if Usuario.objects.filter(correo=correo).exclude(pk=usuario.pk).exists():
        raise DatosInvalidosError("Ese correo ya está registrado.", codigo="correo_duplicado")
    usuario.nombre = nombre
    usuario.correo = correo
    usuario.fecha_nacimiento = fecha_nacimiento
    usuario.edad = Usuario.calcular_edad(fecha_nacimiento) if fecha_nacimiento else None
    if password:
        usuario.set_password(password)
    usuario.save()
    empleado.cargo = cargo
    empleado.salario = salario
    empleado.horas_trabajadas = horas
    empleado.save()
    return empleado


def eliminar_empleado(empleado: Empleado):
    if empleado.ventas.exists():
        raise ReglaNegocioError(
            "No se puede eliminar: el empleado tiene ventas registradas y se protege el historial.",
            codigo="empleado_con_ventas",
        )
    empleado.usuario.delete()


def listar_usuarios(buscar: str = ""):
    qs = Usuario.objects.all().order_by("id_usuario")
    if buscar:
        qs = qs.filter(Q(nombre__icontains=buscar) | Q(correo__icontains=buscar))
    return qs


def rendimiento_empleado(empleado: Empleado) -> dict:
    agg = empleado.ventas.aggregate(
        total_ventas=Count("id_venta"),
        ingresos=Sum("total"),
        promedio=Avg("total"),
    )
    salario = empleado.salario or 0
    ingresos = agg["ingresos"] or 0
    return {
        "empleado": empleado,
        "total_ventas": agg["total_ventas"] or 0,
        "ingresos": ingresos,
        "promedio_venta": agg["promedio"] or 0,
        "ratio": round(float(ingresos) / float(salario), 2) if salario else 0,
        "dias_empresa": (timezone.localdate() - empleado.usuario.registro).days
        if empleado.usuario.registro
        else 0,
    }
