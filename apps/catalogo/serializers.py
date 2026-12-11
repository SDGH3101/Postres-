"""Serializers del catálogo con validaciones de negocio."""
from rest_framework import serializers

from apps.catalogo.models import (
    Categoria,
    ImagenProducto,
    Ingrediente,
    Producto,
    RecetaIngrediente,
)
from apps.catalogo.validators import validar_formato_imagen


class CategoriaSerializer(serializers.ModelSerializer):
    total_productos = serializers.IntegerField(source="productos.count", read_only=True)

    class Meta:
        model = Categoria
        fields = ["id_categoria", "nombre_categoria", "total_productos"]

    def validate_nombre_categoria(self, value):
        value = (value or "").strip()
        if len(value) < 2:
            raise serializers.ValidationError("El nombre debe tener al menos 2 caracteres.")
        qs = Categoria.objects.filter(nombre_categoria__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Ya existe una categoría con ese nombre.")
        return value


class ImagenProductoSerializer(serializers.ModelSerializer):
    producto = serializers.PrimaryKeyRelatedField(
        queryset=Producto.objects.all(), required=False, write_only=True
    )
    url = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = ImagenProducto
        fields = [
            "id_imagen", "producto", "archivo", "url_externa", "alt_text",
            "es_principal", "orden", "url", "creado_en",
        ]
        read_only_fields = ["id_imagen", "url", "creado_en"]

    def get_url(self, obj):
        # None cuando no hay imagen: el cliente puede mostrar un placeholder.
        return obj.url

    def _valor_final(self, campo, attrs):
        if campo in attrs:
            return attrs[campo]
        return getattr(self.instance, campo, None) if self.instance else None

    def validate(self, attrs):
        archivo = self._valor_final("archivo", attrs)
        externa = self._valor_final("url_externa", attrs)
        if bool(archivo) == bool(externa):
            raise serializers.ValidationError(
                "Indica exactamente una fuente: sube un archivo O indica una URL externa."
            )
        archivo_nuevo = attrs.get("archivo")
        if archivo_nuevo and hasattr(archivo_nuevo, "content_type"):
            validar_formato_imagen(archivo_nuevo)
        return attrs


class ProductoSerializer(serializers.ModelSerializer):
    categoria_nombre = serializers.CharField(source="categoria.nombre_categoria", read_only=True)
    estado_inventario = serializers.CharField(read_only=True)
    disponible_para_venta = serializers.BooleanField(read_only=True)
    imagenes = ImagenProductoSerializer(many=True, read_only=True)
    imagen_url = serializers.SerializerMethodField(read_only=True)
    tiene_imagen = serializers.SerializerMethodField(read_only=True)
    margen_por_porcion = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )

    class Meta:
        model = Producto
        fields = [
            "id_producto",
            "descripcion",
            "tipo",
            "categoria",
            "categoria_nombre",
            "precio",
            "stock",
            "stock_minimo",
            "fecha_caducidad",
            "estado_inventario",
            "disponible_para_venta",
            "porciones",
            "costo_receta",
            "costo_por_porcion",
            "margen_por_porcion",
            "imagen_url",
            "tiene_imagen",
            "imagenes",
        ]
        read_only_fields = ["costo_receta", "costo_por_porcion", "margen_por_porcion"]

    def get_imagen_url(self, obj):
        principal = obj.imagen_principal
        return principal.url if principal else None

    def get_tiene_imagen(self, obj):
        return not obj.sin_imagen

    def validate_descripcion(self, value):
        value = (value or "").strip()
        if len(value) < 3:
            raise serializers.ValidationError("La descripción debe tener al menos 3 caracteres.")
        return value

    def validate_precio(self, value):
        if value is None or value < 0:
            raise serializers.ValidationError("El precio no puede ser negativo.")
        return value

    def validate_stock(self, value):
        if value is None or value < 0:
            raise serializers.ValidationError("El stock no puede ser negativo.")
        return value

    def validate_porciones(self, value):
        if value is None or value < 1:
            raise serializers.ValidationError("El número de porciones debe ser al menos 1.")
        return value

    def validate(self, attrs):
        if attrs.get("stock_minimo") is not None and attrs["stock_minimo"] < 0:
            raise serializers.ValidationError({"stock_minimo": "El stock mínimo no puede ser negativo."})
        return attrs


class IngredienteSerializer(serializers.ModelSerializer):
    costo_por_unidad_base = serializers.DecimalField(
        max_digits=12, decimal_places=4, read_only=True
    )
    stock_bajo = serializers.BooleanField(read_only=True)
    estado_stock = serializers.CharField(read_only=True)

    class Meta:
        model = Ingrediente
        fields = [
            "id_ingrediente", "nombre", "descripcion", "unidad",
            "precio_unitario", "precio_actualizado_en",
            "stock_actual", "stock_minimo", "costo_por_unidad_base",
            "stock_bajo", "estado_stock",
            "calorias", "azucares", "grasas",
            "carbohidratos", "proteinas", "activo",
        ]
        read_only_fields = [
            "precio_actualizado_en", "costo_por_unidad_base", "stock_bajo", "estado_stock",
        ]

    def validate_nombre(self, value):
        value = (value or "").strip()
        if len(value) < 2:
            raise serializers.ValidationError("El nombre debe tener al menos 2 caracteres.")
        return value

    def validate_precio_unitario(self, value):
        if value is None or value < 0:
            raise serializers.ValidationError("El precio no puede ser negativo.")
        return value

    def validate(self, attrs):
        for campo in ("stock_actual", "stock_minimo"):
            valor = attrs.get(campo)
            if valor is not None and valor < 0:
                raise serializers.ValidationError({campo: "No puede ser negativo."})
        return attrs


class RecetaIngredienteSerializer(serializers.ModelSerializer):
    producto = serializers.PrimaryKeyRelatedField(
        queryset=Producto.objects.all(), required=False, write_only=True
    )
    ingrediente_nombre = serializers.CharField(source="ingrediente.nombre", read_only=True)
    unidad = serializers.CharField(source="ingrediente.unidad", read_only=True)
    costo_linea = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = RecetaIngrediente
        fields = [
            "id_receta_ingrediente", "producto", "ingrediente", "ingrediente_nombre",
            "unidad", "cantidad", "costo_linea",
        ]
        read_only_fields = ["id_receta_ingrediente", "ingrediente_nombre", "unidad", "costo_linea"]
        # El producto se asigna en el servicio al reemplazar la receta completa;
        # el validador único conjunto automático de DRF exigiría 'producto' en
        # cada ítem. La restricción se mantiene en la base de datos.
        validators = []
