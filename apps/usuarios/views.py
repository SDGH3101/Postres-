"""Vistas web de autenticación, usuarios y personal."""
from django.contrib import messages
from django.contrib.auth import login as auth_login, logout as auth_logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

from apps.core.exceptions import ReglaNegocioError
from apps.core.permissions import rol_requerido
from apps.usuarios.forms import (
    EmpleadoForm,
    LoginForm,
    RegistroClienteForm,
    UsuarioCreateForm,
    UsuarioEditForm,
)
from apps.usuarios.models import Cliente, Empleado, Usuario
from apps.usuarios.services import (
    actualizar_empleado,
    autenticar,
    crear_empleado,
    crear_usuario_con_rol,
    eliminar_empleado,
    rendimiento_empleado,
)


def login_view(request):
    if request.user.is_authenticated:
        return redirect("core:dashboard")
    form = LoginForm(request, data=request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            usuario = form.get_user()
            auth_login(request, usuario)
            messages.success(request, f"¡Bienvenido, {usuario.nombre}!")
            destino = request.POST.get("next") or request.GET.get("next")
            if destino and url_has_allowed_host_and_scheme(
                destino, allowed_hosts={request.get_host()}, require_https=request.is_secure()
            ):
                return redirect(destino)
            return redirect("core:dashboard")
        messages.error(request, "Correo o contraseña incorrectos.")
    return render(request, "auth/login.html", {"form": form})


def register_view(request):
    if request.user.is_authenticated:
        return redirect("core:dashboard")
    form = RegistroClienteForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                usuario = form.save()
                Cliente.objects.create(usuario=usuario)
            messages.success(request, "¡Cuenta creada! Ya puedes iniciar sesión.")
            return redirect("usuarios:login")
        except Exception as exc:  # noqa: BLE001
            messages.error(request, f"No se pudo crear la cuenta: {exc}")
    return render(request, "auth/register.html", {"form": form})


def logout_view(request):
    if request.method != "POST":
        return redirect("core:dashboard")
    auth_logout(request)
    messages.success(request, "Sesión cerrada correctamente.")
    return redirect("usuarios:login")


@rol_requerido("emprendedor")
def usuarios_list(request):
    buscar = (request.GET.get("q") or "").strip()
    usuarios = Usuario.objects.all().order_by("id_usuario")
    if buscar:
        from django.db.models import Q

        usuarios = usuarios.filter(Q(nombre__icontains=buscar) | Q(correo__icontains=buscar))
    return render(request, "usuarios/index.html", {"usuarios": usuarios, "buscar": buscar})


@rol_requerido("emprendedor")
def usuarios_create(request):
    form = UsuarioCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if form.cleaned_data["rol"] not in ("empleado", "cliente"):
            messages.error(request, "Rol no permitido. Solo empleado o cliente.")
            return render(request, "usuarios/create.html", {"form": form})
        try:
            crear_usuario_con_rol(
                nombre=form.cleaned_data["nombre"],
                correo=form.cleaned_data["correo"],
                fecha_nacimiento=form.cleaned_data["fecha_nacimiento"],
                password=form.cleaned_data["password1"],
                rol=form.cleaned_data["rol"],
            )
            messages.success(request, "Usuario creado correctamente.")
            return redirect("usuarios:index")
        except ReglaNegocioError as exc:
            messages.error(request, exc.mensaje)
        except Exception as exc:  # noqa: BLE001
            messages.error(request, f"No se pudo crear el usuario: {exc}")
    return render(request, "usuarios/create.html", {"form": form})


@rol_requerido("emprendedor")
def usuarios_show(request, pk: int):
    usuario = get_object_or_404(Usuario, pk=pk)
    return render(request, "usuarios/show.html", {"usuario": usuario})


@login_required
def usuarios_edit(request, pk: int):
    usuario = get_object_or_404(Usuario, pk=pk)
    if request.user.pk != usuario.pk:
        messages.error(request, "Solo puedes editar tu propio perfil.")
        return redirect("core:dashboard")
    form = UsuarioEditForm(request.POST or None, instance=usuario)
    if request.method == "POST" and form.is_valid():
        usuario = form.save(commit=False)
        if usuario.fecha_nacimiento:
            usuario.edad = Usuario.calcular_edad(usuario.fecha_nacimiento)
        if form.cleaned_data.get("password1"):
            usuario.set_password(form.cleaned_data["password1"])
        usuario.save()
        messages.success(request, "Perfil actualizado.")
        return redirect("usuarios:show", pk=usuario.pk)
    return render(request, "usuarios/edit.html", {"form": form, "usuario": usuario})


@login_required
def usuarios_delete(request, pk: int):
    if request.method != "POST":
        return redirect("core:dashboard")
    usuario = get_object_or_404(Usuario, pk=pk)
    if request.user.pk != usuario.pk:
        messages.error(request, "Solo el propio usuario puede eliminar su cuenta.")
        return redirect("core:dashboard")
    auth_logout(request)
    usuario.delete()
    messages.success(request, "Tu cuenta fue eliminada.")
    return redirect("usuarios:login")


@rol_requerido("emprendedor")
def empleados_list(request):
    empleados = (
        Empleado.objects.select_related("usuario")
        .annotate(total_ventas=Count("ventas"), ingresos_generados=Sum("ventas__total"))
        .order_by("-salario")
    )
    return render(request, "empleados/index.html", {"empleados": empleados})


@rol_requerido("emprendedor")
def empleados_create(request):
    form = EmpleadoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            crear_empleado(
                nombre=form.cleaned_data["nombre"],
                correo=form.cleaned_data["correo"],
                fecha_nacimiento=form.cleaned_data["fecha_nacimiento"],
                password=form.cleaned_data["password1"],
                cargo=form.cleaned_data["cargo"],
                salario=form.cleaned_data["salario"],
                horas_trabajadas=form.cleaned_data["horas_trabajadas"],
            )
            messages.success(request, "Empleado creado correctamente.")
            return redirect("usuarios:empleados")
        except ReglaNegocioError as exc:
            messages.error(request, exc.mensaje)
        except Exception as exc:  # noqa: BLE001
            messages.error(request, f"No se pudo crear el empleado: {exc}")
    return render(request, "empleados/create.html", {"form": form})


@rol_requerido("emprendedor")
def empleados_show(request, pk: int):
    empleado = get_object_or_404(Empleado.objects.select_related("usuario"), pk=pk)
    return render(request, "empleados/show.html", {"r": rendimiento_empleado(empleado)})


@rol_requerido("emprendedor")
def empleados_edit(request, pk: int):
    empleado = get_object_or_404(Empleado.objects.select_related("usuario"), pk=pk)
    form = EmpleadoForm(request.POST or None, usuario=empleado.usuario)
    if request.method == "POST" and form.is_valid():
        try:
            actualizar_empleado(
                empleado,
                nombre=form.cleaned_data["nombre"],
                correo=form.cleaned_data["correo"],
                fecha_nacimiento=form.cleaned_data["fecha_nacimiento"],
                password=form.cleaned_data.get("password1"),
                cargo=form.cleaned_data["cargo"],
                salario=form.cleaned_data["salario"],
                horas=form.cleaned_data["horas_trabajadas"],
            )
            messages.success(request, "Empleado actualizado.")
            return redirect("usuarios:empleados")
        except ReglaNegocioError as exc:
            messages.error(request, exc.mensaje)
        except Exception as exc:  # noqa: BLE001
            messages.error(request, f"No se pudo actualizar el empleado: {exc}")
    return render(request, "empleados/edit.html", {"form": form, "empleado": empleado})


@rol_requerido("emprendedor")
def empleados_delete(request, pk: int):
    if request.method != "POST":
        return redirect("usuarios:empleados")
    empleado = get_object_or_404(Empleado, pk=pk)
    try:
        eliminar_empleado(empleado)
        messages.success(request, "Empleado eliminado.")
    except ReglaNegocioError as exc:
        messages.error(request, exc.mensaje)
    return redirect("usuarios:empleados")
