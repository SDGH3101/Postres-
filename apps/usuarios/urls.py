from django.urls import path

from apps.usuarios import views

app_name = "usuarios"

urlpatterns = [
    path("login/", views.login_view, name="login"),
    path("register/", views.register_view, name="register"),
    path("logout/", views.logout_view, name="logout"),
    path("usuarios/", views.usuarios_list, name="index"),
    path("usuarios/nuevo/", views.usuarios_create, name="create"),
    path("usuarios/<int:pk>/", views.usuarios_show, name="show"),
    path("usuarios/<int:pk>/editar/", views.usuarios_edit, name="edit"),
    path("usuarios/<int:pk>/eliminar/", views.usuarios_delete, name="delete"),
    path("empleados/", views.empleados_list, name="empleados"),
    path("empleados/nuevo/", views.empleados_create, name="empleado_create"),
    path("empleados/<int:pk>/", views.empleados_show, name="empleado_show"),
    path("empleados/<int:pk>/editar/", views.empleados_edit, name="empleado_edit"),
    path("empleados/<int:pk>/eliminar/", views.empleados_delete, name="empleado_delete"),
]
