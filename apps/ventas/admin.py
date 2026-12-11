"""Registro de ventas e ingresos en el admin."""
from django.contrib import admin

from apps.ventas.models import DetalleVenta, Ingreso, Venta


class DetalleVentaInline(admin.TabularInline):
    model = DetalleVenta
    extra = 0
    readonly_fields = ("subtotal",)


@admin.register(Venta)
class VentaAdmin(admin.ModelAdmin):
    list_display = ("id_venta", "fecha", "empleado", "nombre_cliente", "estado", "medio_pago", "total")
    list_filter = ("estado", "medio_pago", "fecha")
    search_fields = ("empleado__usuario__nombre", "cliente__usuario__nombre", "cliente_nombre")
    date_hierarchy = "fecha"
    inlines = [DetalleVentaInline]


@admin.register(Ingreso)
class IngresoAdmin(admin.ModelAdmin):
    list_display = ("id_ingreso", "fecha", "concepto", "producto", "monto")
    list_filter = ("fecha",)
    search_fields = ("concepto",)


@admin.register(DetalleVenta)
class DetalleVentaAdmin(admin.ModelAdmin):
    list_display = ("id_detalle_venta", "venta", "producto", "cantidad", "precio_unitario", "subtotal")
    search_fields = ("producto__descripcion",)
