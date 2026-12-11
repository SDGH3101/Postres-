from django.urls import path

from apps.ventas import views

app_name = "ventas"

urlpatterns = [
    path("ventas/", views.ventas_list, name="index"),
    path("ventas/nueva/", views.ventas_create, name="create"),
    path("ventas/<int:pk>/", views.ventas_show, name="show"),
    path("ventas/<int:pk>/comprobante/", views.ventas_comprobante, name="comprobante"),
    path("ventas/<int:pk>/eliminar/", views.ventas_delete, name="delete"),
    path("ventas/<int:pk>/estado/", views.ventas_estado, name="estado"),
]
