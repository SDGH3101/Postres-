from django.urls import path

from apps.reportes import views

app_name = "reportes"

urlpatterns = [
    path("reportes/", views.reportes_index, name="index"),
    path("reportes/exportar/csv/", views.reportes_csv, name="csv"),
    path("reportes/exportar/excel/", views.reportes_excel, name="excel"),
    path("reportes/imprimir/", views.reportes_imprimir, name="imprimir"),
]
