"""Formularios web de autenticación y gestión de usuarios."""
from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.usuarios.models import Empleado, Usuario


class LoginForm(AuthenticationForm):
    username = forms.EmailField(
        label="Correo electrónico",
        widget=forms.EmailInput(attrs={"placeholder": "correo@email.com", "autofocus": True}),
    )
    password = forms.CharField(
        label="Contraseña",
        widget=forms.PasswordInput(attrs={"placeholder": "••••••••", "id": "pass"}),
    )
    error_messages = {
        "invalid_login": "Correo o contraseña incorrectos.",
        "inactive": "Esta cuenta está desactivada.",
    }


class RegistroClienteForm(forms.ModelForm):
    password1 = forms.CharField(label="Contraseña", widget=forms.PasswordInput(attrs={"id": "pass1"}))
    password2 = forms.CharField(label="Confirmar contraseña", widget=forms.PasswordInput(attrs={"id": "pass2"}))

    class Meta:
        model = Usuario
        fields = ["nombre", "correo", "fecha_nacimiento"]
        widgets = {
            "fecha_nacimiento": forms.DateInput(attrs={"type": "date"}),
            "nombre": forms.TextInput(attrs={"placeholder": "Nombre completo"}),
            "correo": forms.EmailInput(attrs={"placeholder": "correo@email.com"}),
        }

    def clean_correo(self):
        correo = (self.cleaned_data.get("correo") or "").strip().lower()
        if Usuario.objects.filter(correo=correo).exists():
            raise ValidationError("Ese correo ya está registrado.")
        return correo

    def clean_fecha_nacimiento(self):
        fecha = self.cleaned_data.get("fecha_nacimiento")
        if fecha and fecha > timezone.localdate():
            raise ValidationError("La fecha de nacimiento no puede ser futura.")
        return fecha

    def clean(self):
        datos = super().clean()
        pass1, pass2 = datos.get("password1"), datos.get("password2")
        if pass1 and pass2 and pass1 != pass2:
            self.add_error("password2", "Las contraseñas no coinciden.")
        if pass1:
            usuario_temporal = Usuario(
                nombre=datos.get("nombre", ""), correo=datos.get("correo", "")
            )
            try:
                validate_password(pass1, usuario_temporal)
            except ValidationError as exc:
                self.add_error("password1", exc)
        return datos

    def save(self, commit=True):
        usuario = super().save(commit=False)
        usuario.set_password(self.cleaned_data["password1"])
        if usuario.fecha_nacimiento:
            usuario.edad = Usuario.calcular_edad(usuario.fecha_nacimiento)
        if commit:
            usuario.save()
        return usuario


class UsuarioCreateForm(forms.ModelForm):
    """Alta de usuarios: únicamente empleado o cliente."""

    ROLES = [("empleado", "Empleado"), ("cliente", "Cliente")]
    password1 = forms.CharField(label="Contraseña", widget=forms.PasswordInput)
    password2 = forms.CharField(label="Confirmar contraseña", widget=forms.PasswordInput)
    rol = forms.ChoiceField(
        label="Rol",
        choices=ROLES,
        initial="cliente",
        help_text="Solo se pueden crear cuentas de empleado o cliente.",
    )

    class Meta:
        model = Usuario
        fields = ["nombre", "correo", "fecha_nacimiento"]
        widgets = {"fecha_nacimiento": forms.DateInput(attrs={"type": "date"})}

    def clean_correo(self):
        correo = (self.cleaned_data.get("correo") or "").strip().lower()
        if Usuario.objects.filter(correo=correo).exists():
            raise ValidationError("Ese correo ya está registrado.")
        return correo

    def clean_rol(self):
        rol = self.cleaned_data.get("rol")
        if rol not in dict(self.ROLES):
            raise ValidationError("Rol no permitido. Solo empleado o cliente.")
        return rol

    def clean(self):
        datos = super().clean()
        if datos.get("password1") and datos.get("password1") != datos.get("password2"):
            self.add_error("password2", "Las contraseñas no coinciden.")
        return datos


class UsuarioEditForm(forms.ModelForm):
    password1 = forms.CharField(
        label="Nueva contraseña (opcional)", required=False, widget=forms.PasswordInput
    )

    class Meta:
        model = Usuario
        fields = ["nombre", "fecha_nacimiento"]
        widgets = {"fecha_nacimiento": forms.DateInput(attrs={"type": "date"})}


class EmpleadoForm(forms.Form):
    nombre = forms.CharField(label="Nombre completo", max_length=100)
    correo = forms.EmailField(label="Correo electrónico", max_length=100)
    fecha_nacimiento = forms.DateField(
        label="Fecha de nacimiento", widget=forms.DateInput(attrs={"type": "date"})
    )
    password1 = forms.CharField(label="Contraseña", required=False, widget=forms.PasswordInput)
    password2 = forms.CharField(label="Confirmar contraseña", required=False, widget=forms.PasswordInput)
    cargo = forms.CharField(label="Cargo", max_length=80, initial="Empleado")
    salario = forms.DecimalField(label="Salario", max_digits=12, decimal_places=2, min_value=0, initial=0)
    horas_trabajadas = forms.IntegerField(label="Horas trabajadas", min_value=0, initial=0)

    def __init__(self, *args, usuario=None, **kwargs):
        self.usuario = usuario
        super().__init__(*args, **kwargs)
        if usuario:
            self.fields["nombre"].initial = usuario.nombre
            self.fields["correo"].initial = usuario.correo
            self.fields["fecha_nacimiento"].initial = usuario.fecha_nacimiento
            self.fields["password1"].required = False
            empleado = getattr(usuario, "empleado", None)
            if empleado:
                self.fields["cargo"].initial = empleado.cargo
                self.fields["salario"].initial = empleado.salario
                self.fields["horas_trabajadas"].initial = empleado.horas_trabajadas
        else:
            self.fields["password1"].required = True

    def clean_correo(self):
        correo = (self.cleaned_data.get("correo") or "").strip().lower()
        qs = Usuario.objects.filter(correo=correo)
        if self.usuario:
            qs = qs.exclude(pk=self.usuario.pk)
        if qs.exists():
            raise ValidationError("Ese correo ya está registrado.")
        return correo

    def clean(self):
        datos = super().clean()
        if datos.get("password1") != datos.get("password2"):
            self.add_error("password2", "Las contraseñas no coinciden.")
        if datos.get("password1"):
            try:
                validate_password(
                    datos["password1"],
                    Usuario(nombre=datos.get("nombre", ""), correo=datos.get("correo", "")),
                )
            except ValidationError as exc:
                self.add_error("password1", exc)
        return datos
