"""Serializers de finanzas con validaciones de negocio."""
from rest_framework import serializers

from apps.finanzas.models import ComprasMenores, Gasto, Presupuesto


class GastoSerializer(serializers.ModelSerializer):
    emprendedor_nombre = serializers.CharField(source="emprendedor.usuario.nombre", read_only=True)
    diferencia = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = Gasto
        fields = [
            "id_gasto",
            "descripcion",
            "categoria",
            "fecha",
            "monto",
            "presupuesto",
            "diferencia",
            "emprendedor",
            "emprendedor_nombre",
        ]
        read_only_fields = ["emprendedor", "presupuesto"]

    def validate_descripcion(self, value):
        value = (value or "").strip()
        if len(value) < 3:
            raise serializers.ValidationError("La descripción debe tener al menos 3 caracteres.")
        return value

    def validate_monto(self, value):
        if value is None or value <= 0:
            raise serializers.ValidationError("El monto debe ser mayor que cero.")
        return value

    def validate_fecha(self, value):
        from django.utils import timezone

        hoy = timezone.localdate()
        if value and value > hoy:
            raise serializers.ValidationError("La fecha no puede ser futura.")
        if value and value < hoy:
            raise serializers.ValidationError("La fecha no puede ser anterior a hoy.")
        return value


class ComprasMenoresSerializer(serializers.ModelSerializer):
    categoria_nombre = serializers.CharField(source="categoria.nombre_categoria", read_only=True, default=None)
    emprendedor_nombre = serializers.CharField(source="emprendedor.usuario.nombre", read_only=True)

    class Meta:
        model = ComprasMenores
        fields = [
            "id_compra",
            "descripcion",
            "fecha",
            "monto",
            "categoria",
            "categoria_nombre",
            "categoria_gasto",
            "emprendedor",
            "emprendedor_nombre",
        ]
        read_only_fields = ["emprendedor"]

    def validate_descripcion(self, value):
        value = (value or "").strip()
        if len(value) < 3:
            raise serializers.ValidationError("La descripción debe tener al menos 3 caracteres.")
        return value

    def validate_monto(self, value):
        if value is None or value <= 0:
            raise serializers.ValidationError("El monto debe ser mayor que cero.")
        return value

    def validate_fecha(self, value):
        from django.utils import timezone

        if value and value < timezone.localdate():
            raise serializers.ValidationError("La fecha no puede ser anterior a hoy.")
        return value


class PresupuestoSerializer(serializers.ModelSerializer):
    emprendedor_nombre = serializers.CharField(source="emprendedor.usuario.nombre", read_only=True)
    rango_inicio = serializers.DateField(read_only=True)
    rango_fin = serializers.DateField(read_only=True)
    gasto_real = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    porcentaje_usado = serializers.DecimalField(max_digits=6, decimal_places=1, read_only=True)
    saldo_disponible = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    disponible = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    excedido = serializers.BooleanField(read_only=True)

    class Meta:
        model = Presupuesto
        fields = [
            "id_presupuesto",
            "emprendedor",
            "emprendedor_nombre",
            "tipo",
            "monto",
            "fecha_inicio",
            "activo",
            "rango_inicio",
            "rango_fin",
            "gasto_real",
            "porcentaje_usado",
            "saldo_disponible",
            "disponible",
            "excedido",
            "creado_en",
        ]
        read_only_fields = ["emprendedor", "creado_en"]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        inicio, fin = instance.rango_actual()
        data["rango_inicio"] = inicio
        data["rango_fin"] = fin
        data["gasto_real"] = instance.gasto_real()
        data["porcentaje_usado"] = instance.porcentaje_usado()
        data["saldo_disponible"] = instance.saldo_disponible()
        data["disponible"] = instance.disponible()
        data["excedido"] = instance.excedido()
        return data

    def validate_monto(self, value):
        if value is None or value <= 0:
            raise serializers.ValidationError("El monto del presupuesto debe ser mayor que cero.")
        return value
