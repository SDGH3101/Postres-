"""Registro del catálogo en el admin (inventario + recetas + imágenes)."""
from django.contrib import admin

from apps.catalogo.models import Categoria, ImagenProducto, Ingrediente, Producto, RecetaIngrediente
from apps.catalogo.services import recalcular_todos_los_costos


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ("id_categoria", "nombre_categoria", "total_productos")
    search_fields = ("nombre_categoria",)

    @admin.display(description="productos")
    def total_productos(self, obj):
        return obj.productos.count()


class RecetaIngredienteInline(admin.TabularInline):
    model = RecetaIngrediente
    extra = 1
    autocomplete_fields = ("ingrediente",)
    fields = ("ingrediente", "cantidad")


class ImagenProductoInline(admin.TabularInline):
    model = ImagenProducto
    extra = 1
    fields = ("archivo", "url_externa", "alt_text", "es_principal", "orden")


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = (
        "id_producto", "descripcion", "tipo", "categoria", "precio",
        "stock", "porciones", "estado_inventario", "costo_por_porcion",
    )
    list_filter = ("tipo", "categoria")
    search_fields = ("descripcion",)
    list_editable = ("precio", "stock", "porciones")
    readonly_fields = ("costo_receta", "costo_por_porcion")
    inlines = (RecetaIngredienteInline, ImagenProductoInline)
    actions = ("recalcular_costos",)

    @admin.display(description="estado")
    def estado_inventario(self, obj):
        return obj.estado_inventario

    @admin.action(description="Recalcular costos de los productos seleccionados")
    def recalcular_costos(self, request, queryset):
        from apps.catalogo.services import recalcular_costos

        for producto in queryset:
            recalcular_costos(producto.pk)
        self.message_user(request, f"Costos recalculados para {queryset.count()} producto(s).")


@admin.register(Ingrediente)
class IngredienteAdmin(admin.ModelAdmin):
    list_display = (
        "id_ingrediente", "nombre", "unidad", "precio_unitario",
        "stock_actual", "stock_minimo", "precio_actualizado_en", "activo",
    )
    list_filter = ("unidad", "activo")
    search_fields = ("nombre", "descripcion")
    list_editable = ("precio_unitario", "stock_actual", "activo")
    readonly_fields = ("precio_actualizado_en",)
    actions = ("actualizar_precios_y_recalcular",)

    @admin.action(description="Recalcular todos los costos de recetas")
    def actualizar_precios_y_recalcular(self, request, queryset):
        recalcular_todos_los_costos()
        self.message_user(request, "Todos los costos de recetas fueron recalculados.")


@admin.register(RecetaIngrediente)
class RecetaIngredienteAdmin(admin.ModelAdmin):
    list_display = ("producto", "ingrediente", "cantidad", "costo_linea")
    search_fields = ("producto__descripcion", "ingrediente__nombre")
    autocomplete_fields = ("ingrediente",)


@admin.register(ImagenProducto)
class ImagenProductoAdmin(admin.ModelAdmin):
    list_display = ("producto", "es_principal", "orden", "url")
    list_filter = ("es_principal",)
    search_fields = ("producto__descripcion", "url_externa")
