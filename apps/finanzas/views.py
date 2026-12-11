"""Vistas web de finanzas: gastos, compras, ingresos, presupuestos y flujo de caja."""
from datetime import date

from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.core.exceptions import ReglaNegocioError
from apps.core.permissions import rol_requerido
from apps.finanzas.forms import CompraMenorForm, GastoForm, IngresoForm, PresupuestoForm
from apps.finanzas.models import CATEGORIAS_GASTO, ComprasMenores, Gasto, Presupuesto
from apps.finanzas.services import (
    emprendedor_para,
    presupuestos_con_avance,
    registrar_compra_menor,
    registrar_gasto,
    registrar_ingreso,
    resumen_presupuesto,
    saldo_caja,
    total_gastos,
)
from apps.reportes.services import PERIODOS, flujo_caja
from apps.ventas.models import Ingreso


def _fecha(valor):
    try:
        return date.fromisoformat(valor) if valor else None
    except ValueError:
        return None


def _contexto_financiero(request) -> dict:
    """Presupuestos vigentes y saldo de caja para las tarjetas de la UI."""
    try:
        emprendedor = emprendedor_para(request.user)
        presupuestos = resumen_presupuesto(emprendedor)
    except ReglaNegocioError:
        presupuestos = []
    return {"presupuestos": presupuestos, "saldo": saldo_caja()}


@rol_requerido("emprendedor", "empleado")
def compras_index(request):
    gastos = Gasto.objects.select_related("emprendedor__usuario")
    compras = ComprasMenores.objects.select_related("categoria", "emprendedor__usuario")
    q = (request.GET.get("q") or "").strip()
    if q:
        gastos = gastos.filter(Q(descripcion__icontains=q) | Q(categoria__icontains=q))
        compras = compras.filter(
            Q(descripcion__icontains=q)
            | Q(categoria_gasto__icontains=q)
            | Q(categoria__nombre_categoria__icontains=q)
        )
    return render(
        request,
        "compras/index.html",
        {
            "gastos": gastos,
            "compras": compras,
            "totales": total_gastos(),
            "q": q,
            **_contexto_financiero(request),
        },
    )


@rol_requerido("emprendedor", "empleado")
def compras_create(request):
    gasto_form = GastoForm(request.POST or None, prefix="gasto")
    compra_form = CompraMenorForm(request.POST or None, prefix="compra")
    if request.method == "POST":
        tipo = request.POST.get("tipo")
        try:
            emprendedor = emprendedor_para(request.user)
        except ReglaNegocioError as exc:
            messages.error(request, exc.mensaje)
            return redirect("finanzas:compras")

        if tipo == "gasto" and gasto_form.is_valid():
            datos = gasto_form.cleaned_data
            try:
                _, avisos = registrar_gasto(
                    emprendedor=emprendedor,
                    descripcion=datos["descripcion"],
                    categoria=datos["categoria"],
                    fecha=datos["fecha"] or timezone.localdate(),
                    monto=datos["monto"],
                )
                messages.success(request, "Gasto registrado y presupuesto actualizado.")
                for aviso in avisos:
                    messages.warning(request, aviso)
                return redirect("finanzas:compras")
            except ReglaNegocioError as exc:
                messages.error(request, exc.mensaje)
        elif tipo == "compra" and compra_form.is_valid():
            datos = compra_form.cleaned_data
            try:
                _, avisos = registrar_compra_menor(
                    emprendedor=emprendedor,
                    descripcion=datos["descripcion"],
                    categoria_gasto=datos["categoria_gasto"],
                    fecha=datos["fecha"] or timezone.localdate(),
                    monto=datos["monto"],
                )
                messages.success(
                    request,
                    "Gasto operativo registrado: descontó el presupuesto fijo y la caja.",
                )
                for aviso in avisos:
                    messages.warning(request, aviso)
                return redirect("finanzas:compras")
            except ReglaNegocioError as exc:
                messages.error(request, exc.mensaje)
        else:
            messages.error(request, "Revisa los datos del formulario.")

    return render(
        request,
        "compras/create.html",
        {
            "gasto_form": gasto_form,
            "compra_form": compra_form,
            "categorias_gasto": CATEGORIAS_GASTO,
            **_contexto_financiero(request),
        },
    )


@rol_requerido("emprendedor", "empleado")
def ingresos_create(request):
    form = IngresoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        datos = form.cleaned_data
        try:
            registrar_ingreso(
                fecha=datos["fecha"] or timezone.localdate(),
                monto=datos["monto"],
                concepto=datos["concepto"],
            )
            messages.success(
                request, "Ingreso registrado: el saldo de caja se actualizó de inmediato."
            )
            return redirect("finanzas:flujo_caja")
        except ReglaNegocioError as exc:
            messages.error(request, exc.mensaje)

    return render(
        request,
        "compras/ingreso_create.html",
        {
            "form": form,
            "ingresos_recientes": Ingreso.objects.order_by("-fecha", "-id_ingreso")[:8],
            **_contexto_financiero(request),
        },
    )


@rol_requerido("emprendedor", "empleado")
def gastos_edit(request, pk: int):
    gasto = get_object_or_404(Gasto, pk=pk)
    form = GastoForm(request.POST or None, instance=gasto)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Gasto actualizado.")
        return redirect("finanzas:compras")
    return render(request, "compras/edit.html", {"form": form, "gasto": gasto})


@rol_requerido("emprendedor", "empleado")
@require_POST
def gastos_delete(request, pk: int):
    gasto = get_object_or_404(Gasto, pk=pk)
    gasto.delete()
    messages.success(request, "Gasto eliminado.")
    return redirect("finanzas:compras")


@rol_requerido("emprendedor", "empleado")
@require_POST
def compras_delete(request, pk: int):
    compra = get_object_or_404(ComprasMenores, pk=pk)
    compra.delete()
    messages.success(request, "Compra menor eliminada.")
    return redirect("finanzas:compras")


@rol_requerido("emprendedor")
def presupuestos_index(request):
    emprendedor = emprendedor_para(request.user)
    form = PresupuestoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        presupuesto = form.save(commit=False)
        presupuesto.emprendedor = emprendedor
        presupuesto.activo = True
        presupuesto.save()
        messages.success(request, "Presupuesto creado.")
        return redirect("finanzas:presupuestos")
    return render(
        request,
        "presupuestos/index.html",
        {
            "presupuestos": presupuestos_con_avance(emprendedor),
            "form": form,
            "saldo": saldo_caja(),
        },
    )


@rol_requerido("emprendedor")
@require_POST
def presupuestos_delete(request, pk: int):
    emprendedor = emprendedor_para(request.user)
    presupuesto = get_object_or_404(Presupuesto, pk=pk, emprendedor=emprendedor)
    presupuesto.delete()
    messages.success(request, "Presupuesto eliminado.")
    return redirect("finanzas:presupuestos")


@rol_requerido("emprendedor")
def flujo_caja_view(request):
    periodo = request.GET.get("periodo") or "mensual"
    if periodo not in PERIODOS:
        periodo = "mensual"
    inicio = _fecha(request.GET.get("fecha_inicio"))
    fin = _fecha(request.GET.get("fecha_fin"))
    return render(
        request,
        "flujo_caja/index.html",
        {
            "movimientos": flujo_caja(periodo, inicio, fin),
            "saldo": saldo_caja(),
            "periodos": PERIODOS,
            "periodo": periodo,
            "fecha_inicio": request.GET.get("fecha_inicio", ""),
            "fecha_fin": request.GET.get("fecha_fin", ""),
        },
    )
