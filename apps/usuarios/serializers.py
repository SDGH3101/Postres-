"""Serializers de usuarios y perfiles."""
from rest_framework import serializers

from apps.usuarios.models import Cliente, Empleado, Emprendedor, Usuario
from apps.usuarios.services import ROLES_CREACION, crear_usuario_con_rol


class UsuarioSerializer(serializers.ModelSerializer):
    rol = serializers.CharField(read_only=True)

    class Meta:
        model = Usuario
        fields = [
            "id_usuario",
            "nombre",
            "correo",
            "edad",
            "fecha_nacimiento",
            "registro",
            "is_active",
            "rol",
        ]
        read_only_fields = ["registro", "edad"]

    def validate_correo(self, value):
        value = (value or "").strip().lower()
        qs = Usuario.objects.filter(correo=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Ese correo ya está registrado.")
        return value


class UsuarioCreateSerializer(serializers.Serializer):
    """Payload de creación: solo empleado o cliente."""

    nombre = serializers.CharField(max_length=100)
    correo = serializers.EmailField(max_length=100)
    fecha_nacimiento = serializers.DateField(required=False, allow_null=True)
    password = serializers.CharField(write_only=True, min_length=6)
    rol = serializers.ChoiceField(choices=ROLES_CREACION)

    def validate_correo(self, value):
        correo = (value or "").strip().lower()
        if Usuario.objects.filter(correo=correo).exists():
            raise serializers.ValidationError("Ese correo ya está registrado.")
        return correo

    def create(self, validated_data):
        return crear_usuario_con_rol(
            nombre=validated_data["nombre"],
            correo=validated_data["correo"],
            fecha_nacimiento=validated_data.get("fecha_nacimiento"),
            password=validated_data["password"],
            rol=validated_data["rol"],
        )

    def to_representation(self, instance):
        return UsuarioSerializer(instance, context=self.context).data


class EmpleadoSerializer(serializers.ModelSerializer):
    nombre = serializers.CharField(source="usuario.nombre", read_only=True)
    correo = serializers.EmailField(source="usuario.correo", read_only=True)
    total_ventas = serializers.IntegerField(read_only=True)
    ingresos_generados = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)

    class Meta:
        model = Empleado
        fields = [
            "usuario",
            "nombre",
            "correo",
            "cargo",
            "salario",
            "horas_trabajadas",
            "total_ventas",
            "ingresos_generados",
        ]


class ClienteSerializer(serializers.ModelSerializer):
    nombre = serializers.CharField(source="usuario.nombre", read_only=True)
    correo = serializers.EmailField(source="usuario.correo", read_only=True)

    class Meta:
        model = Cliente
        fields = ["usuario", "nombre", "correo"]


class EmprendedorSerializer(serializers.ModelSerializer):
    nombre = serializers.CharField(source="usuario.nombre", read_only=True)
    correo = serializers.EmailField(source="usuario.correo", read_only=True)

    class Meta:
        model = Emprendedor
        fields = ["usuario", "nombre", "correo", "descripcion"]
