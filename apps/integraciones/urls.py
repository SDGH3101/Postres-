from django.urls import path

from apps.integraciones import views

app_name = "integraciones"

urlpatterns = [
    path("integraciones/", views.integraciones_index, name="index"),
    path("integraciones/notificar/", views.enviar_notificacion, name="notificar"),
]
