"""API REST del catálogo."""
from datetime import timedelta

from django.db.models import F, Q
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from apps.catalogo.forms import ImportarProductosForm, importar_productos_csv
from apps.catalogo import nutrition, services
from apps.catalogo.models import Categoria, ImagenProducto, Ingrediente, Producto
from apps.catalogo.serializers import (
    CategoriaSerializer,
    ImagenProductoSerializer,
    IngredienteSerializer,
    ProductoSerializer,
    RecetaIngredienteSerializer,
)
from apps.core.exceptions import DatosInvalidosError
from apps.core.permissions import EsEmprendedor, LecturaAutenticadaEscrituraEmprendedor


class CategoriaViewSet(viewsets.ModelViewSet):
    queryset = Categoria.objects.all()
    serializer_class = CategoriaSerializer
    permission_classes = [LecturaAutenticadaEscrituraEmprendedor]
    search_fields = ["nombre_categoria"]
    ordering_fields = ["nombre_categoria", "id_categoria"]
    ordering = ["nombre_categoria"]


class ProductoViewSet(viewsets.ModelViewSet):
    serializer_class = ProductoSerializer
    permission_classes = [LecturaAutenticadaEscrituraEmprendedor]
    search_fields = ["descripcion", "categoria__nombre_categoria"]
    ordering_fields = ["descripcion", "precio", "stock", "fecha_caducidad", "id_producto"]
    ordering = ["id_producto"]

    def get_queryset(self):
        qs = Producto.objects.select_related("categoria").prefetch_related(
            "imagenes", "receta_ingredientes__ingrediente"
        )
        params = self.request.query_params
        if params.get("tipo"):
            qs = qs.filter(tipo=params["tipo"])
        if params.get("categoria"):
            qs = qs.filter(categoria_id=params["categoria"])
        if params.get("estado"):
            estado = params["estado"]
            hoy = timezone.localdate()
            if estado == "vencido":
                qs = qs.filter(fecha_caducidad__lt=hoy)
            elif estado == "por_vencer":
                qs = qs.filter(fecha_caducidad__gte=hoy, fecha_caducidad__lte=hoy + timedelta(days=3))
            elif estado == "agotado":
                qs = qs.filter(stock__lte=0)
            elif estado == "bajo":
                qs = qs.filter(stock__gt=0, stock__lte=F("stock_minimo"))
        if params.get("disponibles") in {"1", "true", "si"}:
            hoy = timezone.localdate()
            qs = qs.filter(stock__gt=0).filter(
                Q(fecha_caducidad__isnull=True) | Q(fecha_caducidad__gte=hoy)
            )
        return qs

    @action(detail=True, methods=["get"])
    def costos(self, request, pk=None):
        """Costo total de la receta, costo por porción y margen."""
        producto = self.get_object()
        return Response(
            {
                "producto": producto.descripcion,
                "porciones": producto.porciones,
                "costo_receta": f"{producto.costo_receta:.2f}",
                "costo_por_porcion": f"{producto.costo_por_porcion:.2f}",
                "precio_venta": f"{producto.precio:.2f}",
                "margen_por_porcion": f"{producto.margen_por_porcion:.2f}",
                "moneda": "COP",
            }
        )

    @action(detail=True, methods=["get"])
    def nutricion(self, request, pk=None):
        """Valores aproximados según ingredientes y cantidades de la receta."""
        datos = services.calcular_nutricion(self.get_object())
        for seccion in ("totales", "por_porcion"):
            datos[seccion] = {
                clave: f"{valor:.2f}" for clave, valor in datos[seccion].items()
            }
        return Response(datos)

    @action(detail=True, methods=["get", "put"], url_path="receta")
    def receta(self, request, pk=None):
        """GET: ver receta. PUT: reemplazarla por completo de forma atómica."""
        producto = self.get_object()
        if request.method == "GET":
            qs = producto.receta_ingredientes.select_related("ingrediente")
            return Response(RecetaIngredienteSerializer(qs, many=True).data)

        items = request.data.get("ingredientes")
        if not isinstance(items, list):
            raise DatosInvalidosError(
                "Se espera una lista 'ingredientes' con {ingrediente, cantidad}.",
                codigo="receta_invalida",
            )
        serializer = RecetaIngredienteSerializer(data=items, many=True)
        serializer.is_valid(raise_exception=True)
        lineas = services.reemplazar_receta(producto, serializer.validated_data)
        return Response(
            RecetaIngredienteSerializer(lineas, many=True).data,
            status=status.HTTP_200_OK,
        )

    @action(
        detail=True,
        methods=["post"],
        url_path="imagenes",
        parser_classes=[MultiPartParser, FormParser],
    )
    def agregar_imagen(self, request, pk=None):
        """Asocia una imagen subida o una URL externa al producto."""
        producto = self.get_object()
        serializer = ImagenProductoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        imagen = serializer.save(producto=producto)
        return Response(
            ImagenProductoSerializer(imagen).data, status=status.HTTP_201_CREATED
        )

    @action(detail=False, methods=["get"], url_path="stock-bajo")
    def stock_bajo(self, request):
        qs = Producto.stock_bajo().select_related("categoria")
        return Response(self.get_serializer(qs, many=True).data)

    @action(detail=False, methods=["get"], url_path="por-vencer")
    def por_vencer(self, request):
        qs = Producto.por_vencer(3).select_related("categoria")
        return Response(self.get_serializer(qs, many=True).data)

    @action(
        detail=False,
        methods=["post"],
        url_path="importar",
        permission_classes=[EsEmprendedor],
        parser_classes=[MultiPartParser, FormParser],
    )
    def importar(self, request):
        form = ImportarProductosForm(request.POST, request.FILES)
        if not form.is_valid():
            return Response(
                {
                    "error": True,
                    "codigo": "archivo_invalido",
                    "mensaje": "Archivo inválido.",
                    "detalles": form.errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        resultado = importar_productos_csv(form.cleaned_data["archivo"])
        codigo = status.HTTP_207_MULTI_STATUS if resultado["errores"] else status.HTTP_201_CREATED
        return Response(resultado, status=codigo)


class IngredienteViewSet(viewsets.ModelViewSet):
    """CRUD de ingredientes y actualización de precios."""

    queryset = Ingrediente.objects.all()
    serializer_class = IngredienteSerializer
    permission_classes = [LecturaAutenticadaEscrituraEmprendedor]
    search_fields = ["nombre"]
    ordering_fields = ["nombre", "precio_unitario", "precio_actualizado_en"]
    ordering = ["nombre"]

    @action(detail=True, methods=["patch"], url_path="actualizar-precio")
    def actualizar_precio(self, request, pk=None):
        ingrediente = self.get_object()
        if "precio_unitario" not in request.data:
            raise DatosInvalidosError(
                "El campo precio_unitario es obligatorio.", codigo="precio_invalido"
            )
        serializer = self.get_serializer(
            ingrediente,
            data={"precio_unitario": request.data["precio_unitario"]},
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        services.actualizar_precio(
            ingrediente, serializer.validated_data["precio_unitario"]
        )
        return Response(self.get_serializer(ingrediente).data)

    @action(detail=True, methods=["post"], url_path="completar-nutricion")
    def completar_nutricion(self, request, pk=None):
        """Opcional: rellena datos nutricionales ausentes vía API pública."""
        return Response(nutrition.completar_desde_api(self.get_object()))

    @action(detail=False, methods=["get"], url_path="stock-bajo")
    def stock_bajo(self, request):
        """Materias primas por debajo del stock mínimo configurado."""
        qs = Ingrediente.objects.filter(
            activo=True, stock_actual__lte=F("stock_minimo")
        ).order_by("nombre")
        return Response(self.get_serializer(qs, many=True).data)


class ImagenProductoViewSet(viewsets.ModelViewSet):
    """Edición y borrado de imágenes individuales."""

    queryset = ImagenProducto.objects.select_related("producto")
    serializer_class = ImagenProductoSerializer
    permission_classes = [LecturaAutenticadaEscrituraEmprendedor]
    parser_classes = [MultiPartParser, FormParser]
