"""Registro de finanzas en el admin."""
from django.contrib import admin

from apps.finanzas.models import ComprasMenores, Gasto, Presupuesto


@admin.register(Gasto)
class GastoAdmin(admin.ModelAdmin):
    list_display = ("id_gasto", "descripcion", "categoria", "fecha", "monto")
    list_filter = ("categoria", "fecha")
    search_fields = ("descripcion",)
    date_hierarchy = "fecha"


@admin.register(ComprasMenores)
class ComprasMenoresAdmin(admin.ModelAdmin):
    list_display = ("id_compra", "descripcion", "categoria_gasto", "categoria", "fecha", "monto")
    list_filter = ("categoria_gasto", "categoria", "fecha")
    search_fields = ("descripcion",)
    date_hierarchy = "fecha"


@admin.register(Presupuesto)
class PresupuestoAdmin(admin.ModelAdmin):
    list_display = ("id_presupuesto", "emprendedor", "tipo", "monto", "fecha_inicio", "activo")
    list_filter = ("tipo", "activo")
