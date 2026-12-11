"""URLconf principal del proyecto Postres Mariangel (Django + DRF)."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView
from rest_framework.authtoken.views import obtain_auth_token
from rest_framework.routers import DefaultRouter

from apps.catalogo.api import (
    CategoriaViewSet,
    ImagenProductoViewSet,
    IngredienteViewSet,
    ProductoViewSet,
)
from apps.finanzas.api import ComprasMenoresViewSet, GastoViewSet, PresupuestoViewSet
from apps.integraciones import api as integraciones_api
from apps.integraciones.api import IntegracionLogViewSet, NotificacionViewSet
from apps.reportes import api as reportes_api
from apps.usuarios.api import (
    ClienteViewSet,
    EmpleadoViewSet,
    EmprendedorViewSet,
    UsuarioViewSet,
)
from apps.ventas.api import VentaViewSet

router = DefaultRouter()
router.register("categorias", CategoriaViewSet, basename="categoria")
router.register("productos", ProductoViewSet, basename="producto")
router.register("ingredientes", IngredienteViewSet, basename="ingrediente")
router.register("imagenes", ImagenProductoViewSet, basename="imagen")
router.register("ventas", VentaViewSet, basename="venta")
router.register("gastos", GastoViewSet, basename="gasto")
router.register("compras-menores", ComprasMenoresViewSet, basename="compra-menor")
router.register("presupuestos", PresupuestoViewSet, basename="presupuesto")
router.register("usuarios", UsuarioViewSet, basename="usuario")
router.register("empleados", EmpleadoViewSet, basename="empleado")
router.register("clientes", ClienteViewSet, basename="cliente")
router.register("emprendedores", EmprendedorViewSet, basename="emprendedor")
router.register("integraciones/logs", IntegracionLogViewSet, basename="integracion-log")
router.register("integraciones/notificaciones", NotificacionViewSet, basename="notificacion")

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="core:dashboard", permanent=False), name="inicio"),
    path("admin/", admin.site.urls),
    # Web (sesión + CSRF)
    path("", include("apps.usuarios.urls")),
    path("", include("apps.core.urls")),
    path("", include("apps.catalogo.urls")),
    path("", include("apps.ventas.urls")),
    path("", include("apps.finanzas.urls")),
    path("", include("apps.reportes.urls")),
    path("", include("apps.integraciones.urls")),
    # API REST v1
    path("api/v1/auth/token/", obtain_auth_token, name="api_token"),
    path("api/v1/reportes/kpis/", reportes_api.kpis, name="api_reportes_kpis"),
    path("api/v1/reportes/estadisticas/", reportes_api.estadisticas, name="api_reportes_estadisticas"),
    path("api/v1/reportes/periodos/", reportes_api.periodos, name="api_reportes_periodos"),
    path("api/v1/reportes/productos-mas-vendidos/", reportes_api.mas_vendidos, name="api_reportes_top"),
    path("api/v1/reportes/ventas-por-categoria/", reportes_api.por_categoria, name="api_reportes_categoria"),
    path("api/v1/reportes/ventas-por-empleado/", reportes_api.por_empleado, name="api_reportes_empleado"),
    path("api/v1/reportes/gastos-por-categoria/", reportes_api.gastos_categoria, name="api_reportes_gastos"),
    path("api/v1/reportes/balance/", reportes_api.balance, name="api_reportes_balance"),
    path("api/v1/reportes/flujo-caja/", reportes_api.caja, name="api_reportes_caja"),
    path("api/v1/reportes/productos-sin-rotacion/", reportes_api.sin_rotacion, name="api_reportes_rotacion"),
    path("api/v1/reportes/ventas/", reportes_api.detalle_ventas, name="api_reportes_ventas"),
    path("api/v1/reportes/exportar/csv/", reportes_api.exportar_csv, name="api_reportes_csv"),
    path("api/v1/reportes/exportar/excel/", reportes_api.exportar_excel, name="api_reportes_excel"),
    path("api/v1/integraciones/notificar/", integraciones_api.notificar, name="api_notificar"),
    path("api/v1/", include(router.urls)),
]

# Las imágenes subidas se sirven desde /media/ solo en desarrollo.
# En producción deben servirlas Nginx o un almacenamiento de objetos.
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

handler403 = "apps.core.views.error_403"
handler404 = "apps.core.views.error_404"
handler500 = "apps.core.views.error_500"
