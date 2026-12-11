"""Formularios de ventas con carrito multi-producto dinámico (formset)."""
from django import forms
from django.forms import formset_factory
from django.utils import timezone

from apps.catalogo.models import Producto
from apps.usuarios.models import Empleado
from apps.ventas.models import Venta


class VentaForm(forms.Form):
    fecha = forms.DateField(
        label="Fecha", initial=timezone.localdate, widget=forms.DateInput(attrs={"type": "date"})
    )
    empleado = forms.ModelChoiceField(
        label="Empleado responsable",
        queryset=Empleado.objects.select_related("usuario").all(),
        empty_label="Selecciona un empleado",
    )
    cliente_nombre = forms.CharField(
        label="Nombre del cliente",
        max_length=100,
        strip=True,
        widget=forms.TextInput(attrs={"placeholder": "Ej. María López", "autocomplete": "off"}),
        help_text="Escribe el nombre completo de quien recibe la venta.",
    )
    medio_pago = forms.ChoiceField(label="Medio de pago", choices=Venta.MEDIOS_PAGO)
    estado = forms.ChoiceField(label="Estado", choices=Venta.ESTADOS, initial=Venta.ESTADO_PAGADO)

    def clean_fecha(self):
        fecha = self.cleaned_data["fecha"]
        if fecha > timezone.localdate():
            raise forms.ValidationError("La fecha no puede ser futura.")
        return fecha

    def clean_cliente_nombre(self):
        nombre = (self.cleaned_data.get("cliente_nombre") or "").strip()
        if not nombre:
            raise forms.ValidationError("El nombre del cliente es obligatorio.")
        return nombre


class ItemVentaForm(forms.Form):
    producto = forms.ModelChoiceField(
        label="Producto",
        queryset=Producto.disponibles().order_by("descripcion"),
        empty_label="Selecciona un producto",
        required=False,
    )
    cantidad = forms.IntegerField(label="Cantidad", min_value=1, initial=1, required=False)

    def clean(self):
        datos = super().clean()
        producto, cantidad = datos.get("producto"), datos.get("cantidad")
        if producto and not cantidad:
            self.add_error("cantidad", "Indica la cantidad.")
        if cantidad and not producto:
            self.add_error("producto", "Selecciona un producto.")
        return datos


# Sin tope de productos: el JS agrega/elimina formularios y actualiza TOTAL_FORMS.
ItemVentaFormSet = formset_factory(
    ItemVentaForm,
    extra=1,
    min_num=1,
    max_num=10000,
    validate_min=True,
    can_delete=False,
    absolute_max=10000,
)
