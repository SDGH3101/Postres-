"""Formulario de filtros multicriterio para reportes."""
from datetime import date

from django import forms
from django.utils import timezone

from apps.catalogo.models import Categoria, Producto
from apps.reportes.services import FiltrosVenta
from apps.usuarios.models import Cliente, Empleado
from apps.ventas.models import Venta


class FiltrosReporteForm(forms.Form):
    PERIODOS = [(p, p.capitalize()) for p in ("diario", "semanal", "mensual", "anual")]

    periodo = forms.ChoiceField(label="Periodo", choices=PERIODOS, required=False, initial="mensual")
    fecha_inicio = forms.DateField(
        label="Desde", required=False, widget=forms.DateInput(attrs={"type": "date"})
    )
    fecha_fin = forms.DateField(
        label="Hasta", required=False, widget=forms.DateInput(attrs={"type": "date"})
    )
    categoria = forms.ModelChoiceField(
        label="Categoría", queryset=Categoria.objects.all(), required=False, empty_label="Todas"
    )
    empleado = forms.ModelChoiceField(
        label="Empleado",
        queryset=Empleado.objects.select_related("usuario").all(),
        required=False,
        empty_label="Todos",
    )
    producto = forms.ModelChoiceField(
        label="Producto", queryset=Producto.objects.all(), required=False, empty_label="Todos"
    )
    cliente = forms.ModelChoiceField(
        label="Cliente",
        queryset=Cliente.objects.select_related("usuario").all(),
        required=False,
        empty_label="Todos",
    )
    medio_pago = forms.ChoiceField(
        label="Medio de pago", choices=[("", "Todos")] + Venta.MEDIOS_PAGO, required=False
    )
    estado = forms.ChoiceField(
        label="Estado", choices=[("", "Todos")] + Venta.ESTADOS, required=False
    )
    q = forms.CharField(label="Buscar", required=False, max_length=100)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            campo.widget.attrs.setdefault("class", "")

    def clean(self):
        datos = super().clean()
        inicio, fin = datos.get("fecha_inicio"), datos.get("fecha_fin")
        if inicio and fin and inicio > fin:
            raise forms.ValidationError("La fecha «Desde» no puede ser posterior a la fecha «Hasta».")
        if fin and fin > timezone.localdate():
            raise forms.ValidationError("La fecha «Hasta» no puede ser futura.")
        return datos

    def a_filtros(self) -> FiltrosVenta:
        if not self.is_valid():
            return FiltrosVenta()
        d = self.cleaned_data
        return FiltrosVenta(
            fecha_inicio=d.get("fecha_inicio"),
            fecha_fin=d.get("fecha_fin"),
            categoria=d["categoria"].pk if d.get("categoria") else None,
            empleado=d["empleado"].pk if d.get("empleado") else None,
            producto=d["producto"].pk if d.get("producto") else None,
            cliente=d["cliente"].pk if d.get("cliente") else None,
            medio_pago=d.get("medio_pago") or None,
            estado=d.get("estado") or None,
            buscar=(d.get("q") or "").strip() or None,
        )


def filtros_desde_get(params) -> tuple[FiltrosVenta, FiltrosReporteForm, str]:
    """Construye filtros y formulario a partir de request.GET (sin lanzar errores)."""
    form = FiltrosReporteForm(params or None)
    form.is_valid()  # normaliza y valida; los errores se muestran en la plantilla
    periodo = (params.get("periodo") if params else None) or "mensual"
    if periodo not in ("diario", "semanal", "mensual", "anual"):
        periodo = "mensual"
    return form.a_filtros(), form, periodo


def rango_texto(inicio: date | None, fin: date | None) -> str:
    if not inicio and not fin:
        return "Todo el historial"
    if inicio and fin:
        return f"{inicio:%d/%m/%Y} — {fin:%d/%m/%Y}"
    if inicio:
        return f"Desde {inicio:%d/%m/%Y}"
    return f"Hasta {fin:%d/%m/%Y}"
