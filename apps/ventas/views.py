"""Vistas web de ventas."""
from datetime import date

from django.contrib import messages
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.catalogo.models import Producto
from apps.core.exceptions import ReglaNegocioError
from apps.core.permissions import rol_requerido
from apps.reportes.services import FiltrosVenta, ventas_filtradas
from apps.usuarios.models import Empleado
from apps.ventas.forms import ItemVentaFormSet, VentaForm
from apps.ventas.models import Venta
from apps.ventas.pdf import generar_comprobante_pdf, nombre_archivo
from apps.ventas.services import cambiar_estado, eliminar_venta, registrar_venta


def _parse_fecha(valor):
    try:
        return date.fromisoformat(valor) if valor else None
    except ValueError:
        return None


@rol_requerido("emprendedor", "empleado")
def ventas_list(request):
    filtros = FiltrosVenta(
        fecha_inicio=_parse_fecha(request.GET.get("fecha_inicio")),
        fecha_fin=_parse_fecha(request.GET.get("fecha_fin")),
        estado=(request.GET.get("estado") or "").strip() or None,
        medio_pago=(request.GET.get("medio_pago") or "").strip() or None,
        empleado=int(request.GET["empleado"]) if request.GET.get("empleado", "").isdigit() else None,
        buscar=(request.GET.get("q") or "").strip() or None,
    )
    ventas = ventas_filtradas(filtros)
    return render(
        request,
        "ventas/index.html",
        {
            "ventas": ventas,
            "filtros": request.GET,
            "estados": Venta.ESTADOS,
            "medios": Venta.MEDIOS_PAGO,
            "empleados": Empleado.objects.select_related("usuario"),
            "total_filtrado": sum((v.total for v in ventas), 0),
        },
    )


@rol_requerido("emprendedor", "empleado")
def ventas_create(request):
    form = VentaForm(request.POST or None)
    formset = ItemVentaFormSet(request.POST or None, prefix="items")
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        items = [
            {"producto_id": f.cleaned_data["producto"].pk, "cantidad": f.cleaned_data["cantidad"]}
            for f in formset
            if f.cleaned_data.get("producto") and f.cleaned_data.get("cantidad")
        ]
        try:
            venta = registrar_venta(
                empleado_id=form.cleaned_data["empleado"].pk,
                fecha=form.cleaned_data["fecha"],
                medio_pago=form.cleaned_data["medio_pago"],
                estado=form.cleaned_data["estado"],
                cliente_nombre=form.cleaned_data["cliente_nombre"],
                items=items,
            )
            messages.success(
                request,
                f"Venta #{venta.id_venta} registrada por ${venta.total:,.0f}. Stock descontado automáticamente.",
            )
            return redirect("ventas:show", pk=venta.pk)
        except ReglaNegocioError as exc:
            messages.error(request, exc.mensaje)
        except Exception as exc:  # noqa: BLE001
            messages.error(request, f"No se pudo registrar la venta: {exc}")
    productos = (
        Producto.disponibles()
        .select_related("categoria")
        .prefetch_related("imagenes")
        .order_by("descripcion")
    )
    productos_carrito = [
        {
            "id": p.pk,
            "nombre": p.descripcion,
            "precio": str(p.precio),
            "imagen": p.imagen_principal.url if p.imagen_principal else "",
        }
        for p in productos
    ]
    return render(
        request,
        "ventas/create.html",
        {
            "form": form,
            "formset": formset,
            "productos": productos,
            "productos_carrito": productos_carrito,
        },
    )


@rol_requerido("emprendedor", "empleado")
def ventas_show(request, pk: int):
    venta = get_object_or_404(
        Venta.objects.select_related("empleado__usuario", "cliente__usuario").prefetch_related(
            "detalles__producto__imagenes"
        ),
        pk=pk,
    )
    return render(request, "ventas/show.html", {"venta": venta})


@rol_requerido("emprendedor", "empleado")
def ventas_comprobante(request, pk: int):
    """Descarga web del comprobante PDF del pedido."""
    venta = get_object_or_404(Venta, pk=pk)
    respuesta = HttpResponse(
        generar_comprobante_pdf(venta), content_type="application/pdf"
    )
    respuesta["Content-Disposition"] = f'inline; filename="{nombre_archivo(venta)}"'
    return respuesta


@rol_requerido("emprendedor", "empleado")
@require_POST
def ventas_delete(request, pk: int):
    venta = get_object_or_404(Venta, pk=pk)
    try:
        eliminar_venta(venta)
        messages.success(request, "Venta eliminada y stock restaurado.")
    except Exception as exc:  # noqa: BLE001
        messages.error(request, f"No se pudo eliminar la venta: {exc}")
    return redirect("ventas:index")


@rol_requerido("emprendedor", "empleado")
@require_POST
def ventas_estado(request, pk: int):
    venta = get_object_or_404(Venta, pk=pk)
    nuevo = request.POST.get("estado", "")
    try:
        cambiar_estado(venta, nuevo)
        messages.success(request, f"Estado actualizado a «{venta.get_estado_display()}».")
    except ReglaNegocioError as exc:
        messages.error(request, exc.mensaje)
    return redirect("ventas:show", pk=pk)
