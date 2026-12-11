from django.urls import path

from apps.catalogo import views

app_name = "catalogo"

urlpatterns = [
    path("catalogo/", views.catalogo, name="catalogo"),
    path("productos/", views.productos_list, name="productos"),
    path("productos/nuevo/", views.productos_create, name="producto_create"),
    path("productos/importar/", views.productos_importar, name="producto_importar"),
    path(
        "productos/importar/plantilla/",
        views.productos_importar_plantilla,
        name="producto_importar_plantilla",
    ),
    path("productos/<int:pk>/", views.productos_show, name="producto_show"),
    path("productos/<int:pk>/editar/", views.productos_edit, name="producto_edit"),
    path("productos/<int:pk>/eliminar/", views.productos_delete, name="producto_delete"),
    path("categorias/", views.categorias_list, name="categorias"),
    path("categorias/<int:pk>/eliminar/", views.categorias_delete, name="categoria_delete"),
    # Recetas
    path("recetas/", views.recetas_list, name="recetas"),
    path("recetas/nueva/", views.receta_edit, name="receta_create"),
    path("recetas/<int:pk>/", views.receta_detalle, name="receta_detalle"),
    path("recetas/<int:pk>/editar/", views.receta_edit, name="receta_edit"),
    # Materias primas / insumos
    path("materias-primas/", views.materias_primas_list, name="materias_primas"),
    path("materias-primas/nueva/", views.materia_prima_create, name="materia_prima_create"),
    path("materias-primas/<int:pk>/editar/", views.materia_prima_edit, name="materia_prima_edit"),
    path("materias-primas/<int:pk>/eliminar/", views.materia_prima_delete, name="materia_prima_delete"),
]
