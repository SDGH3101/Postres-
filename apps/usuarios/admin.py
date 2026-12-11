"""Registro de usuarios y perfiles en el admin de Django."""
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from apps.usuarios.models import Cliente, Empleado, Emprendedor, Usuario


@admin.register(Usuario)
class UsuarioAdmin(BaseUserAdmin):
    ordering = ("id_usuario",)
    list_display = ("correo", "nombre", "rol", "is_active", "is_staff", "registro")
    list_filter = ("is_active", "is_staff", "is_superuser")
    search_fields = ("nombre", "correo")
    fieldsets = (
        (None, {"fields": ("correo", "password")}),
        ("Datos personales", {"fields": ("nombre", "edad", "fecha_nacimiento", "registro")}),
        ("Permisos", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Fechas", {"fields": ("last_login",)}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("correo", "nombre", "password1", "password2", "is_staff", "is_superuser"),
            },
        ),
    )

    @admin.display(description="rol")
    def rol(self, obj):
        return obj.rol


@admin.register(Emprendedor)
class EmprendedorAdmin(admin.ModelAdmin):
    list_display = ("usuario", "descripcion")
    search_fields = ("usuario__nombre", "usuario__correo")


@admin.register(Empleado)
class EmpleadoAdmin(admin.ModelAdmin):
    list_display = ("usuario", "cargo", "salario", "horas_trabajadas")
    list_filter = ("cargo",)
    search_fields = ("usuario__nombre", "usuario__correo")


@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = ("usuario",)
    search_fields = ("usuario__nombre", "usuario__correo")
