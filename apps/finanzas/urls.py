from django.urls import path

from apps.finanzas import views

app_name = "finanzas"

urlpatterns = [
    path("compras/", views.compras_index, name="compras"),
    path("compras/nueva/", views.compras_create, name="compras_create"),
    path("ingresos/nuevo/", views.ingresos_create, name="ingresos_create"),
    path("compras/<int:pk>/editar/", views.gastos_edit, name="gasto_edit"),
    path("compras/<int:pk>/eliminar/", views.gastos_delete, name="gasto_delete"),
    path("compras-menores/<int:pk>/eliminar/", views.compras_delete, name="compra_delete"),
    path("presupuestos/", views.presupuestos_index, name="presupuestos"),
    path("presupuestos/<int:pk>/eliminar/", views.presupuestos_delete, name="presupuesto_delete"),
    path("flujo-caja/", views.flujo_caja_view, name="flujo_caja"),
]
