"""Catálogo: categorías, inventario, recetas, ingredientes e imágenes."""
from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from apps.catalogo.validators import validar_formato_imagen


class Categoria(models.Model):
    id_categoria = models.BigAutoField(primary_key=True)
    nombre_categoria = models.CharField("nombre de categoría", max_length=80, unique=True)

    class Meta:
        db_table = "categoria"
        verbose_name = "categoría"
        verbose_name_plural = "categorías"
        ordering = ["nombre_categoria"]

    def __str__(self) -> str:
        return self.nombre_categoria

    def clean(self):
        if not (self.nombre_categoria or "").strip():
            raise ValidationError({"nombre_categoria": "El nombre de la categoría es obligatorio."})


class Producto(models.Model):
    TIPO_POSTRE = "postre"
    TIPO_BEBIDA = "bebida"
    TIPO_OTRO = "otro"
    TIPOS = [
        (TIPO_POSTRE, "Postre"),
        (TIPO_BEBIDA, "Bebida"),
        (TIPO_OTRO, "Otro"),
    ]

    id_producto = models.BigAutoField(primary_key=True)
    descripcion = models.CharField("descripción", max_length=200)
    tipo = models.CharField("tipo", max_length=10, choices=TIPOS, default=TIPO_POSTRE, db_index=True)
    categoria = models.ForeignKey(
        Categoria,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="productos",
        db_column="id_categoria",
        verbose_name="categoría",
    )
    precio = models.DecimalField(
        "precio", max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    stock = models.PositiveIntegerField("stock", default=0)
    fecha_caducidad = models.DateField("fecha de caducidad", null=True, blank=True)
    stock_minimo = models.PositiveIntegerField("stock mínimo", default=5)

    # Receta/nutrición: un producto puede representar varias porciones.
    porciones = models.PositiveIntegerField(
        "porciones de la receta", default=1, validators=[MinValueValidator(1)]
    )
    costo_receta = models.DecimalField(
        "costo de la receta", max_digits=12, decimal_places=2, default=0, editable=False
    )
    costo_por_porcion = models.DecimalField(
        "costo por porción", max_digits=12, decimal_places=2, default=0, editable=False
    )

    class Meta:
        db_table = "producto"
        verbose_name = "producto"
        verbose_name_plural = "productos"
        ordering = ["id_producto"]
        constraints = [
            models.CheckConstraint(check=Q(precio__gte=0), name="producto_precio_no_negativo"),
            models.CheckConstraint(check=Q(stock__gte=0), name="producto_stock_no_negativo"),
        ]
        indexes = [
            models.Index(fields=["tipo", "stock"], name="idx_producto_tipo_stock"),
            models.Index(fields=["fecha_caducidad"], name="idx_producto_caducidad"),
        ]

    def __str__(self) -> str:
        return self.descripcion

    def clean(self):
        if self.descripcion and len(self.descripcion.strip()) < 3:
            raise ValidationError({"descripcion": "La descripción debe tener al menos 3 caracteres."})
        if self.precio is not None and self.precio < 0:
            raise ValidationError({"precio": "El precio no puede ser negativo."})
        if self.stock is not None and self.stock < 0:
            raise ValidationError({"stock": "El stock no puede ser negativo."})

    @property
    def dias_para_caducar(self) -> int | None:
        if not self.fecha_caducidad:
            return None
        return (self.fecha_caducidad - timezone.localdate()).days

    @property
    def estado_inventario(self) -> str:
        """Misma precedencia que el modelo Java: vencido > por_vencer > agotado > bajo > ok."""
        dias = self.dias_para_caducar
        if dias is not None:
            if dias < 0:
                return "vencido"
            if dias <= 3:
                return "por_vencer"
        if self.stock is not None and self.stock <= 0:
            return "agotado"
        if self.stock is not None and self.stock_minimo is not None and self.stock <= self.stock_minimo:
            return "bajo"
        return "ok"

    @property
    def disponible_para_venta(self) -> bool:
        return self.stock > 0 and (self.fecha_caducidad is None or self.fecha_caducidad >= timezone.localdate())

    @property
    def imagen_principal(self):
        """Imagen principal (o la primera). Devuelve None si el postre no tiene imagen."""
        prefetched = self._prefetched_objects_cache.get("imagenes") if hasattr(self, "_prefetched_objects_cache") else None
        if prefetched is not None:
            principal = next((img for img in prefetched if img.es_principal), None)
            return principal or (prefetched[0] if prefetched else None)
        return self.imagenes.filter(es_principal=True).first() or self.imagenes.first()

    @property
    def sin_imagen(self) -> bool:
        return self.imagen_principal is None

    @property
    def margen_por_porcion(self):
        return self.precio - self.costo_por_porcion

    @classmethod
    def disponibles(cls):
        hoy = timezone.localdate()
        return cls.objects.filter(stock__gt=0).filter(
            Q(fecha_caducidad__isnull=True) | Q(fecha_caducidad__gte=hoy)
        )

    @classmethod
    def stock_bajo(cls):
        return cls.objects.filter(stock__lte=F("stock_minimo"))

    @classmethod
    def vencidos(cls):
        return cls.objects.filter(fecha_caducidad__isnull=False, fecha_caducidad__lt=timezone.localdate())

    @classmethod
    def por_vencer(cls, dias: int = 3):
        hoy = timezone.localdate()
        return cls.objects.filter(
            fecha_caducidad__isnull=False,
            fecha_caducidad__gte=hoy,
            fecha_caducidad__lte=hoy + timedelta(days=dias),
        )


# ---------------------------------------------------------------------------
# Receta, ingredientes e imágenes (nueva funcionalidad del catálogo)
# ---------------------------------------------------------------------------
UNIDADES_MEDIDA = [
    ("g", "Gramo (g)"),
    ("kg", "Kilogramo (kg)"),
    ("ml", "Mililitro (ml)"),
    ("L", "Litro (L)"),
    ("und", "Unidad (und)"),
]

# Factor hacia la unidad base de cada magnitud (gramos, mililitros o unidades).
A_UNIDAD_BASE = {
    "g": Decimal("1"),
    "kg": Decimal("1000"),
    "ml": Decimal("1"),
    "L": Decimal("1000"),
    "und": Decimal("1"),
    # Compatibilidad con registros históricos que usaban "u".
    "u": Decimal("1"),
}


class Ingrediente(models.Model):
    """Materia prima con stock, precio unitario y tabla nutricional por 100 unidades base."""

    id_ingrediente = models.BigAutoField(primary_key=True)
    nombre = models.CharField("nombre", max_length=120, unique=True)
    descripcion = models.CharField(
        "especificaciones", max_length=200, blank=True, default="",
        help_text="Marca, presentación o especificaciones del insumo (opcional).",
    )
    unidad = models.CharField("unidad de medida", max_length=3, choices=UNIDADES_MEDIDA, default="g")
    precio_unitario = models.DecimalField(
        "precio de compra", max_digits=12, decimal_places=2, default=0,
        validators=[MinValueValidator(0)],
        help_text="Precio por 1 unidad indicada (por ejemplo, $ por kg o $ por unidad).",
    )
    stock_actual = models.DecimalField(
        "stock actual", max_digits=12, decimal_places=3, default=0,
        validators=[MinValueValidator(0)],
        help_text="Existencias disponibles en la unidad indicada.",
    )
    stock_minimo = models.DecimalField(
        "stock mínimo", max_digits=12, decimal_places=3, default=0,
        validators=[MinValueValidator(0)],
        help_text="Umbral para activar la alerta de stock bajo.",
    )
    precio_actualizado_en = models.DateTimeField("precio actualizado en", default=timezone.now)

    # Tabla nutricional local por cada 100 g / 100 ml / 100 unidades.
    calorias = models.DecimalField("calorías (kcal/100)", max_digits=8, decimal_places=2, default=0)
    azucares = models.DecimalField("azúcares (g/100)", max_digits=8, decimal_places=2, default=0)
    grasas = models.DecimalField("grasas (g/100)", max_digits=8, decimal_places=2, default=0)
    carbohidratos = models.DecimalField("carbohidratos (g/100)", max_digits=8, decimal_places=2, default=0)
    proteinas = models.DecimalField("proteínas (g/100)", max_digits=8, decimal_places=2, default=0)

    activo = models.BooleanField("activo", default=True)

    class Meta:
        db_table = "ingrediente"
        verbose_name = "ingrediente"
        verbose_name_plural = "ingredientes"
        ordering = ["nombre"]

    def __str__(self) -> str:
        return f"{self.nombre} ({self.get_unidad_display()})"

    @property
    def precio_por_base(self) -> Decimal:
        """Precio por gramo / mililitro / unidad base."""
        return self.precio_unitario / A_UNIDAD_BASE[self.unidad]

    @property
    def costo_por_unidad_base(self) -> Decimal:
        """Alias explícito del costo unitario en la unidad base (g, ml o und)."""
        return self.precio_por_base

    @property
    def stock_bajo(self) -> bool:
        return self.stock_actual is not None and self.stock_actual <= (self.stock_minimo or 0)

    @property
    def estado_stock(self) -> str:
        if self.stock_actual is not None and self.stock_actual <= 0:
            return "agotado"
        return "bajo" if self.stock_bajo else "ok"

    def cantidad_a_base(self, cantidad) -> Decimal:
        return Decimal(cantidad) * A_UNIDAD_BASE[self.unidad]

    def clean(self):
        if self.precio_unitario is not None and self.precio_unitario < 0:
            raise ValidationError({"precio_unitario": "El precio no puede ser negativo."})
        if self.stock_actual is not None and self.stock_actual < 0:
            raise ValidationError({"stock_actual": "El stock actual no puede ser negativo."})
        if self.stock_minimo is not None and self.stock_minimo < 0:
            raise ValidationError({"stock_minimo": "El stock mínimo no puede ser negativo."})
        if self.unidad and self.unidad not in dict(UNIDADES_MEDIDA):
            raise ValidationError({"unidad": "Unidad de medida no válida."})


class RecetaIngrediente(models.Model):
    """Cantidad de un ingrediente dentro de la receta de un producto."""

    id_receta_ingrediente = models.BigAutoField(primary_key=True)
    producto = models.ForeignKey(
        Producto, on_delete=models.CASCADE, related_name="receta_ingredientes",
        db_column="id_producto", verbose_name="producto",
    )
    ingrediente = models.ForeignKey(
        Ingrediente, on_delete=models.PROTECT, related_name="usos_receta",
        db_column="id_ingrediente", verbose_name="ingrediente",
    )
    cantidad = models.DecimalField(
        "cantidad", max_digits=10, decimal_places=3, default=0,
        validators=[MinValueValidator(0)],
        help_text="Cantidad en la unidad de medida del ingrediente.",
    )

    class Meta:
        db_table = "receta_ingrediente"
        verbose_name = "ingrediente de receta"
        verbose_name_plural = "ingredientes de receta"
        ordering = ["ingrediente__nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["producto", "ingrediente"], name="ingrediente_unico_por_producto"
            ),
            models.CheckConstraint(check=Q(cantidad__gte=0), name="receta_cantidad_no_negativa"),
        ]

    def __str__(self) -> str:
        return f"{self.producto} ← {self.cantidad} {self.ingrediente.unidad} de {self.ingrediente}"

    @property
    def costo_linea(self) -> Decimal:
        return self.ingrediente.cantidad_a_base(self.cantidad) * self.ingrediente.precio_por_base


class ImagenProducto(models.Model):
    """Imagen del producto: archivo local subido o URL externa (exactamente una)."""

    id_imagen = models.BigAutoField(primary_key=True)
    producto = models.ForeignKey(
        Producto, on_delete=models.CASCADE, related_name="imagenes",
        db_column="id_producto", verbose_name="producto",
    )
    archivo = models.ImageField(
        "archivo", upload_to="productos/%Y/%m/", blank=True, null=True,
        validators=[validar_formato_imagen],
    )
    url_externa = models.URLField("URL externa", blank=True, null=True)
    alt_text = models.CharField("texto alternativo", max_length=160, blank=True, default="")
    es_principal = models.BooleanField("es principal", default=False)
    orden = models.PositiveIntegerField("orden", default=0)
    creado_en = models.DateTimeField("creado en", auto_now_add=True)

    class Meta:
        db_table = "imagen_producto"
        verbose_name = "imagen del producto"
        verbose_name_plural = "imágenes del producto"
        ordering = ["orden", "id_imagen"]

    def __str__(self) -> str:
        return self.archivo.name if self.archivo else (self.url_externa or "Sin imagen")

    def clean(self):
        if bool(self.archivo) == bool(self.url_externa):
            raise ValidationError(
                "Indica exactamente una fuente: sube un archivo O indica una URL externa."
            )

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)
        # Solo una imagen principal por producto.
        if self.es_principal:
            type(self).objects.filter(
                producto=self.producto, es_principal=True
            ).exclude(pk=self.pk).update(es_principal=False)

    @property
    def url(self) -> str | None:
        """URL pública de la imagen; None si no hay fuente válida."""
        if self.archivo:
            try:
                return self.archivo.url
            except ValueError:
                return None
        return self.url_externa or None
