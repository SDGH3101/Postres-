"""Modelos de usuarios, roles y perfiles (paridad con el esquema Java/JPA)."""
from datetime import date

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


class UsuarioManager(BaseUserManager):
    """Manager de autenticación por correo (equivalente a UsuarioRepository)."""

    use_in_migrations = True

    def _normalizar_correo(self, correo: str) -> str:
        if not correo:
            raise ValueError("El correo es obligatorio.")
        return self.normalize_email(correo).strip().lower()

    def create_user(self, correo: str, nombre: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_active", True)
        usuario = self.model(correo=self._normalizar_correo(correo), nombre=(nombre or "").strip(), **extra_fields)
        if password:
            usuario.set_password(password)
        else:
            usuario.set_unusable_password()
        usuario.full_clean(exclude=["password", "last_login", "groups", "user_permissions"])
        usuario.save(using=self._db)
        return usuario

    def create_superuser(self, correo: str, nombre: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("El superusuario debe tener is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("El superusuario debe tener is_superuser=True.")
        return self.create_user(correo, nombre, password, **extra_fields)


class Usuario(AbstractBaseUser, PermissionsMixin):
    """Tabla `usuario` del proyecto Java, adaptada al sistema de auth de Django."""

    id_usuario = models.BigAutoField(primary_key=True)
    nombre = models.CharField("nombre", max_length=100)
    correo = models.EmailField("correo electrónico", max_length=100, unique=True, db_index=True)
    edad = models.PositiveSmallIntegerField("edad", null=True, blank=True)
    fecha_nacimiento = models.DateField("fecha de nacimiento", null=True, blank=True)
    registro = models.DateField("fecha de registro", default=date.today)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)

    objects = UsuarioManager()

    USERNAME_FIELD = "correo"
    REQUIRED_FIELDS = ["nombre"]

    class Meta:
        db_table = "usuario"
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"
        ordering = ["id_usuario"]

    def __str__(self) -> str:
        return f"{self.nombre} <{self.correo}>"

    def save(self, *args, **kwargs):
        if self.correo:
            self.correo = self.correo.strip().lower()
        if self.fecha_nacimiento and not self.edad:
            self.edad = self.calcular_edad(self.fecha_nacimiento)
        super().save(*args, **kwargs)

    @staticmethod
    def calcular_edad(fecha_nacimiento: date) -> int:
        hoy = timezone.localdate()
        return hoy.year - fecha_nacimiento.year - (
            (hoy.month, hoy.day) < (fecha_nacimiento.month, fecha_nacimiento.day)
        )

    @property
    def rol(self) -> str:
        """Rol derivado de las tablas de perfil, igual que detectarRol() en Java."""
        if hasattr(self, "emprendedor"):
            return "emprendedor"
        if hasattr(self, "empleado"):
            return "empleado"
        if hasattr(self, "cliente"):
            return "cliente"
        return "sin_rol"

    @property
    def es_emprendedor(self) -> bool:
        return self.rol == "emprendedor"

    @property
    def es_empleado(self) -> bool:
        return self.rol == "empleado"

    @property
    def es_cliente(self) -> bool:
        return self.rol == "cliente"

    def clean(self):
        super().clean()
        if self.fecha_nacimiento and self.fecha_nacimiento > timezone.localdate():
            raise ValidationError({"fecha_nacimiento": "La fecha de nacimiento no puede ser futura."})
        if self.fecha_nacimiento and self.edad:
            esperada = self.calcular_edad(self.fecha_nacimiento)
            if self.edad != esperada:
                raise ValidationError({"edad": f"La edad no coincide con la fecha de nacimiento ({esperada})."})


class Emprendedor(models.Model):
    usuario = models.OneToOneField(
        Usuario,
        on_delete=models.CASCADE,
        primary_key=True,
        db_column="id_usuario",
        related_name="emprendedor",
    )
    descripcion = models.CharField("descripción", max_length=300, blank=True, default="")

    class Meta:
        db_table = "emprendedor"
        verbose_name = "emprendedor"
        verbose_name_plural = "emprendedores"

    def __str__(self) -> str:
        return f"Emprendedor: {self.usuario.nombre}"


class Empleado(models.Model):
    usuario = models.OneToOneField(
        Usuario,
        on_delete=models.CASCADE,
        primary_key=True,
        db_column="id_usuario",
        related_name="empleado",
    )
    cargo = models.CharField("cargo", max_length=80, blank=True, default="")
    salario = models.DecimalField(
        "salario", max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    horas_trabajadas = models.PositiveSmallIntegerField("horas trabajadas", default=0)

    class Meta:
        db_table = "empleado"
        verbose_name = "empleado"
        verbose_name_plural = "empleados"
        ordering = ["-salario"]

    def __str__(self) -> str:
        return f"Empleado: {self.usuario.nombre} ({self.cargo or 'sin cargo'})"


class Cliente(models.Model):
    usuario = models.OneToOneField(
        Usuario,
        on_delete=models.CASCADE,
        primary_key=True,
        db_column="id_usuario",
        related_name="cliente",
    )

    class Meta:
        db_table = "cliente"
        verbose_name = "cliente"
        verbose_name_plural = "clientes"

    def __str__(self) -> str:
        return f"Cliente: {self.usuario.nombre}"
