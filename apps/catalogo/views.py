"""Vistas web del catálogo e inventario."""
import csv
import io
from datetime import timedelta

from django.contrib import messages
from django.db.models import Count, F, Q
from django.forms import inlineformset_factory
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from apps.catalogo.forms import (
    CategoriaForm,
    ImportarProductosForm,
    IngredienteForm,
    ProductoForm,
    RecetaIngredienteForm,
    RecetaProductoForm,
    importar_productos_csv,
)
from apps.catalogo.models import Categoria, Ingrediente, Producto, RecetaIngrediente
from apps.catalogo.services import calcular_nutricion, reemplazar_receta
from apps.core.exceptions import ReglaNegocioError
from apps.core.permissions import rol_requerido


def _filtrar_productos(request):
    qs = Producto.objects.select_related("categoria").prefetch_related("imagenes")
    q = (request.GET.get("q") or "").strip()
    tipo = (request.GET.get("tipo") or "").strip()
    categoria = (request.GET.get("categoria") or "").strip()
    estado = (request.GET.get("estado") or "").strip()
    if q:
        qs = qs.filter(descripcion__icontains=q)
    if tipo:
        qs = qs.filter(tipo=tipo)
    if categoria.isdigit():
        qs = qs.filter(categoria_id=int(categoria))
    hoy = timezone.localdate()
    if estado == "vencido":
        qs = qs.filter(fecha_caducidad__lt=hoy)
    elif estado == "por_vencer":
        qs = qs.filter(fecha_caducidad__gte=hoy, fecha_caducidad__lte=hoy + timedelta(days=3))
    elif estado == "agotado":
        qs = qs.filter(stock__lte=0)
    elif estado == "bajo":
        qs = qs.filter(stock__gt=0, stock__lte=F("stock_minimo"))
    return qs, {"q": q, "tipo": tipo, "categoria": categoria, "estado": estado}


@rol_requerido("emprendedor", "empleado")
def productos_list(request):
    qs, filtros = _filtrar_productos(request)
    return render(
        request,
        "productos/index.html",
        {
            "productos": qs,
            "categorias": Categoria.objects.all(),
            "filtros": filtros,
            "tipos": Producto.TIPOS,
            "insumos_bajos": Ingrediente.objects.filter(
                activo=True, stock_actual__lte=F("stock_minimo")
            ).count(),
        },
    )


@rol_requerido("emprendedor", "empleado")
def productos_create(request):
    form = ProductoForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Producto registrado correctamente.")
        return redirect("catalogo:productos")
    return render(request, "productos/create.html", {"form": form})


@rol_requerido("emprendedor", "empleado")
def productos_show(request, pk: int):
    producto = get_object_or_404(
        Producto.objects.select_related("categoria").prefetch_related("imagenes"), pk=pk
    )
    return render(request, "productos/show.html", {"producto": producto})


@rol_requerido("emprendedor", "empleado")
def productos_edit(request, pk: int):
    producto = get_object_or_404(Producto.objects.prefetch_related("imagenes"), pk=pk)
    form = ProductoForm(request.POST or None, request.FILES or None, instance=producto)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Producto actualizado.")
        return redirect("catalogo:productos")
    return render(request, "productos/edit.html", {"form": form, "producto": producto})


@rol_requerido("emprendedor", "empleado")
def productos_delete(request, pk: int):
    if request.method != "POST":
        return redirect("catalogo:productos")
    producto = get_object_or_404(Producto, pk=pk)
    try:
        producto.delete()
        messages.success(request, "Producto eliminado.")
    except Exception:  # ProtectedError por ventas asociadas
        messages.error(
            request,
            "No se puede eliminar el producto porque tiene ventas asociadas. Conserva el historial.",
        )
    return redirect("catalogo:productos")


@rol_requerido("emprendedor", "empleado")
def productos_importar(request):
    form = ImportarProductosForm(request.POST or None, request.FILES or None)
    resultado = None
    if request.method == "POST" and form.is_valid():
        try:
            resultado = importar_productos_csv(form.cleaned_data["archivo"])
            if resultado["errores"]:
                messages.warning(
                    request,
                    f"Carga completada con {len(resultado['errores'])} fila(s) con error. "
                    f"Creados: {resultado['creados']}, actualizados: {resultado['actualizados']}.",
                )
            else:
                messages.success(
                    request,
                    f"Carga exitosa: {resultado['creados']} creados, {resultado['actualizados']} actualizados.",
                )
        except Exception as exc:  # noqa: BLE001
            messages.error(request, f"No se pudo procesar el archivo: {exc}")
    return render(request, "productos/importar.html", {"form": form, "resultado": resultado})


@rol_requerido("emprendedor", "empleado")
def productos_importar_plantilla(request):
    """Descarga un CSV de ejemplo con todas las columnas admitidas."""
    buffer = io.StringIO()
    escritor = csv.writer(buffer, delimiter=",", lineterminator="\r\n")
    escritor.writerow(
        ["descripcion", "precio", "stock", "tipo", "categoria", "stock_minimo", "fecha_caducidad", "porciones"]
    )
    escritor.writerows(
        [
            ["Cheesecake de Maracuyá", "12500", "15", "postre", "Cheesecakes", "5", "2026-12-20", "8"],
            ["Tiramisú Clásico", "14000", "10", "postre", "Postres Fríos", "5", "2026-12-18", "6"],
            ["Brownie con Helado", "9500", "20", "postre", "Horneados", "5", "2026-12-25", "1"],
            ["Limonada de Coco", "8000", "30", "bebida", "Bebidas Frías", "8", "2026-12-15", "1"],
            ["Café Latte", "6500", "50", "bebida", "Cafetería", "10", "", "1"],
            ["Caja de Regalo Especial", "3500", "40", "otro", "Empaques", "10", "", "1"],
        ]
    )

    respuesta = HttpResponse(
        "\ufeff" + buffer.getvalue(), content_type="text/csv; charset=utf-8"
    )
    respuesta["Content-Disposition"] = 'attachment; filename="plantilla_productos.csv"'
    return respuesta


def catalogo(request):
    qs = Producto.objects.select_related("categoria").prefetch_related("imagenes").order_by("descripcion")
    q = (request.GET.get("q") or "").strip()
    categoria = (request.GET.get("categoria") or "").strip()
    if q:
        qs = qs.filter(descripcion__icontains=q)
    if categoria.isdigit():
        qs = qs.filter(categoria_id=int(categoria))
    return render(
        request,
        "catalogo/index.html",
        {
            "productos": qs,
            "categorias": Categoria.objects.all(),
            "q": q,
            "categoria": categoria,
        },
    )


@rol_requerido("emprendedor")
def categorias_list(request):
    form = CategoriaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Categoría creada.")
        return redirect("catalogo:categorias")
    return render(
        request,
        "catalogo/categorias.html",
        {"categorias": Categoria.objects.all(), "form": form},
    )


@rol_requerido("emprendedor")
def categorias_delete(request, pk: int):
    if request.method != "POST":
        return redirect("catalogo:categorias")
    categoria = get_object_or_404(Categoria, pk=pk)
    categoria.delete()
    messages.success(request, "Categoría eliminada.")
    return redirect("catalogo:categorias")


# ---------------------------------------------------------------------------
# Recetas (GUI sobre el mismo servicio que usa la API)
# ---------------------------------------------------------------------------
@rol_requerido("emprendedor", "empleado")
def recetas_list(request):
    qs = (
        Producto.objects.select_related("categoria")
        .prefetch_related("imagenes", "receta_ingredientes__ingrediente")
        .annotate(num_ingredientes=Count("receta_ingredientes"))
        .order_by("-num_ingredientes", "descripcion")
    )
    q = (request.GET.get("q") or "").strip()
    if q:
        qs = qs.filter(descripcion__icontains=q)

    sin_receta = (
        Producto.objects.annotate(num_ingredientes=Count("receta_ingredientes"))
        .filter(num_ingredientes=0)
        .order_by("descripcion")
    )
    insumos_bajos = Ingrediente.objects.filter(
        activo=True, stock_actual__lte=F("stock_minimo")
    ).order_by("nombre")
    return render(
        request,
        "catalogo/recetas.html",
        {
            "productos": qs,
            "sin_receta": sin_receta,
            "insumos_bajos": insumos_bajos,
            "q": q,
            "total_recetas": Producto.objects.filter(
                receta_ingredientes__isnull=False
            ).distinct().count(),
        },
    )


@rol_requerido("emprendedor", "empleado")
def receta_detalle(request, pk: int):
    producto = get_object_or_404(
        Producto.objects.select_related("categoria").prefetch_related(
            "imagenes", "receta_ingredientes__ingrediente"
        ),
        pk=pk,
    )
    return render(
        request,
        "catalogo/receta_detalle.html",
        {
            "producto": producto,
            "lineas": producto.receta_ingredientes.all(),
            "nutricion": calcular_nutricion(producto),
        },
    )


@rol_requerido("emprendedor", "empleado")
def receta_edit(request, pk: int | None = None):
    """Crea o reemplaza la receta completa de un producto (misma lógica que la API)."""
    if pk is not None:
        producto = get_object_or_404(Producto, pk=pk)
    else:
        producto_id = request.GET.get("producto") or request.POST.get("producto")
        if not producto_id:
            productos = (
                Producto.objects.annotate(num_ingredientes=Count("receta_ingredientes"))
                .order_by("-num_ingredientes", "descripcion")
            )
            return render(
                request,
                "catalogo/receta_seleccion.html",
                {"productos": productos},
            )
        producto = get_object_or_404(Producto, pk=producto_id)

    LineaFormSet = inlineformset_factory(
        Producto,
        RecetaIngrediente,
        form=RecetaIngredienteForm,
        extra=1,
        can_delete=True,
        validate_min=False,
    )
    form = RecetaProductoForm(request.POST or None, instance=producto)
    formset = LineaFormSet(
        request.POST or None, instance=producto, prefix="lineas"
    )

    if request.method == "POST" and form.is_valid() and formset.is_valid():
        form.save()
        items = []
        for linea in formset.forms:
            datos = getattr(linea, "cleaned_data", None) or {}
            if datos.get("DELETE"):
                continue
            ingrediente = datos.get("ingrediente")
            cantidad = datos.get("cantidad")
            if ingrediente and cantidad:
                items.append(
                    {"ingrediente_id": ingrediente.pk, "cantidad": cantidad}
                )
        try:
            reemplazar_receta(producto, items)
            messages.success(
                request,
                f"Receta guardada: {len(items)} ingrediente(s) y costos recalculados.",
            )
            return redirect("catalogo:receta_detalle", pk=producto.pk)
        except ReglaNegocioError as exc:
            messages.error(request, exc.mensaje)

    return render(
        request,
        "catalogo/receta_edit.html",
        {
            "producto": producto,
            "form": form,
            "formset": formset,
            "ingredientes_activos": Ingrediente.objects.filter(activo=True).order_by("nombre"),
        },
    )


# ---------------------------------------------------------------------------
# Materias primas / inventario de insumos
# ---------------------------------------------------------------------------
@rol_requerido("emprendedor", "empleado")
def materias_primas_list(request):
    qs = Ingrediente.objects.all().order_by("nombre")
    q = (request.GET.get("q") or "").strip()
    estado = (request.GET.get("estado") or "").strip()
    if q:
        qs = qs.filter(Q(nombre__icontains=q) | Q(descripcion__icontains=q))
    if estado == "bajo":
        qs = qs.filter(stock_actual__lte=F("stock_minimo"))
    elif estado == "agotado":
        qs = qs.filter(stock_actual__lte=0)
    elif estado == "ok":
        qs = qs.filter(stock_actual__gt=F("stock_minimo"))

    return render(
        request,
        "catalogo/materias_primas.html",
        {
            "ingredientes": qs,
            "q": q,
            "estado": estado,
            "total_insumos": Ingrediente.objects.count(),
            "insumos_bajos": Ingrediente.objects.filter(
                activo=True, stock_actual__lte=F("stock_minimo")
            ).count(),
            "insumos_agotados": Ingrediente.objects.filter(stock_actual__lte=0).count(),
        },
    )


@rol_requerido("emprendedor", "empleado")
def materia_prima_create(request):
    form = IngredienteForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        ingrediente = form.save()
        messages.success(
            request, f"Materia prima «{ingrediente.nombre}» registrada."
        )
        return redirect("catalogo:materias_primas")
    return render(
        request,
        "catalogo/materia_prima_form.html",
        {"form": form, "titulo": "Nueva materia prima", "ingrediente": None},
    )


@rol_requerido("emprendedor", "empleado")
def materia_prima_edit(request, pk: int):
    ingrediente = get_object_or_404(Ingrediente, pk=pk)
    form = IngredienteForm(request.POST or None, instance=ingrediente)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(
            request,
            "Materia prima actualizada. Los costos de las recetas se recalcularon.",
        )
        return redirect("catalogo:materias_primas")
    return render(
        request,
        "catalogo/materia_prima_form.html",
        {"form": form, "titulo": "Editar materia prima", "ingrediente": ingrediente},
    )


@rol_requerido("emprendedor", "empleado")
def materia_prima_delete(request, pk: int):
    if request.method != "POST":
        return redirect("catalogo:materias_primas")
    ingrediente = get_object_or_404(Ingrediente, pk=pk)
    try:
        ingrediente.delete()
        messages.success(request, "Materia prima eliminada.")
    except Exception:  # noqa: BLE001 - ProtectedError si está en una receta
        messages.error(
            request,
            "No se puede eliminar: la materia prima está asociada a una receta. "
            "Quita el ingrediente de las recetas o desactívalo.",
        )
    return redirect("catalogo:materias_primas")
