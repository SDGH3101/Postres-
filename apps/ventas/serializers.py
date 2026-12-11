"""Serializers de ventas con validación y creación transaccional."""
from rest_framework import serializers

from apps.usuarios.models import Cliente, Empleado
from apps.ventas.models import DetalleVenta, Ingreso, Venta
from apps.ventas.services import registrar_venta


class DetalleVentaSerializer(serializers.ModelSerializer):
    producto_id = serializers.IntegerField(read_only=True)
    producto = serializers.CharField(source="producto.descripcion", read_only=True)
    producto_imagen = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = DetalleVenta
        fields = [
            "id_detalle_venta", "producto_id", "producto", "producto_imagen",
            "cantidad", "precio_unitario", "subtotal",
        ]

    def get_producto_imagen(self, obj):
        imagen = obj.producto.imagen_principal
        return imagen.url if imagen else None


class IngresoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Ingreso
        fields = ["id_ingreso", "fecha", "monto", "concepto", "producto", "detalle_venta"]


class VentaSerializer(serializers.ModelSerializer):
    empleado_nombre = serializers.CharField(source="empleado.usuario.nombre", read_only=True)
    cliente_nombre = serializers.CharField(source="nombre_cliente", read_only=True)
    estado_display = serializers.CharField(source="get_estado_display", read_only=True)
    medio_pago_display = serializers.CharField(source="get_medio_pago_display", read_only=True)
    detalles = DetalleVentaSerializer(many=True, read_only=True)
    resumen_productos = serializers.CharField(read_only=True)
    cantidad_items = serializers.IntegerField(read_only=True)

    class Meta:
        model = Venta
        fields = [
            "id_venta",
            "fecha",
            "total",
            "medio_pago",
            "medio_pago_display",
            "estado",
            "estado_display",
            "empleado",
            "empleado_nombre",
            "cliente",
            "cliente_nombre",
            "detalles",
            "resumen_productos",
            "cantidad_items",
            "creado_en",
        ]
        read_only_fields = ["total", "creado_en"]


class ItemVentaSerializer(serializers.Serializer):
    producto_id = serializers.IntegerField(min_value=1)
    cantidad = serializers.IntegerField(min_value=1)


class VentaCreateSerializer(serializers.Serializer):
    fecha = serializers.DateField(required=False)
    empleado = serializers.PrimaryKeyRelatedField(queryset=Empleado.objects.all())
    # El nombre se captura manualmente; el FK se mantiene solo para integraciones antiguas.
    cliente = serializers.PrimaryKeyRelatedField(queryset=Cliente.objects.all(), required=False, allow_null=True)
    cliente_nombre = serializers.CharField(max_length=100, trim_whitespace=True)
    medio_pago = serializers.ChoiceField(choices=Venta.MEDIOS_PAGO)
    estado = serializers.ChoiceField(choices=Venta.ESTADOS, default=Venta.ESTADO_PAGADO)
    items = ItemVentaSerializer(many=True, allow_empty=False)

    def validate(self, attrs):
        fecha = attrs.get("fecha")
        if fecha:
            from django.utils import timezone

            if fecha > timezone.localdate():
                raise serializers.ValidationError({"fecha": "La fecha no puede ser futura."})
        return attrs

    def create(self, validated_data):
        items = validated_data.pop("items")
        return registrar_venta(
            empleado_id=validated_data["empleado"].pk,
            fecha=validated_data.get("fecha"),
            medio_pago=validated_data["medio_pago"],
            estado=validated_data.get("estado", Venta.ESTADO_PAGADO),
            cliente_id=validated_data.get("cliente").pk if validated_data.get("cliente") else None,
            cliente_nombre=validated_data["cliente_nombre"],
            items=items,
        )

    def to_representation(self, instance):
        return VentaSerializer(instance, context=self.context).data


class CambiarEstadoSerializer(serializers.Serializer):
    estado = serializers.ChoiceField(choices=Venta.ESTADOS)
