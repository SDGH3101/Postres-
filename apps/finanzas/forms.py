"""Formularios de gastos, compras menores, ingresos y presupuestos."""
from datetime import timedelta

from django import forms
from django.utils import timezone

from apps.finanzas.models import ComprasMenores, Gasto, Presupuesto
from apps.ventas.models import Ingreso


class _FechaNoPasadaMixin:
    """Restringe la fecha al día actual en el control y al validar el formulario."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        campo = self.fields.get("fecha")
        if campo is not None:
            campo.widget.attrs["min"] = timezone.localdate().isoformat()

    def clean_fecha(self):
        fecha = self.cleaned_data.get("fecha")
        if fecha and fecha < timezone.localdate():
            raise forms.ValidationError("La fecha no puede ser anterior a hoy.")
        return fecha


class GastoForm(_FechaNoPasadaMixin, forms.ModelForm):
    class Meta:
        model = Gasto
        # `presupuesto` se omitió a propósito: el descuento se calcula con los
        # registros reales del periodo y se muestra como saldo disponible.
        fields = ["descripcion", "categoria", "fecha", "monto"]
        widgets = {
            "fecha": forms.DateInput(attrs={"type": "date"}),
            "monto": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
            "descripcion": forms.TextInput(attrs={"placeholder": "Ej. Insumos noviembre"}),
        }

    def clean_monto(self):
        monto = self.cleaned_data["monto"]
        if monto is not None and monto <= 0:
            raise forms.ValidationError("El monto debe ser mayor que cero.")
        return monto


class CompraMenorForm(_FechaNoPasadaMixin, forms.ModelForm):
    class Meta:
        model = ComprasMenores
        fields = ["descripcion", "fecha", "monto", "categoria_gasto"]
        widgets = {
            "fecha": forms.DateInput(attrs={"type": "date"}),
            "monto": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
            "descripcion": forms.TextInput(attrs={"placeholder": "Ej. Fresas 2 kg"}),
        }

    def clean_monto(self):
        monto = self.cleaned_data["monto"]
        if monto is not None and monto <= 0:
            raise forms.ValidationError("El monto debe ser mayor que cero.")
        return monto


class IngresoForm(forms.ModelForm):
    """Ingreso manual de caja (ventas, abonos, aportes, etc.)."""

    class Meta:
        model = Ingreso
        fields = ["fecha", "monto", "concepto"]
        widgets = {
            "fecha": forms.DateInput(attrs={"type": "date"}),
            "monto": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
            "concepto": forms.TextInput(attrs={"placeholder": "Ej. Abono pedido especial"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["fecha"].widget.attrs["max"] = timezone.localdate().isoformat()

    def clean_fecha(self):
        fecha = self.cleaned_data.get("fecha")
        if fecha and fecha > timezone.localdate():
            raise forms.ValidationError("La fecha no puede ser futura.")
        return fecha

    def clean_monto(self):
        monto = self.cleaned_data["monto"]
        if monto is not None and monto <= 0:
            raise forms.ValidationError("El monto debe ser mayor que cero.")
        return monto

    def clean_concepto(self):
        concepto = (self.cleaned_data.get("concepto") or "").strip()
        if len(concepto) < 3:
            raise forms.ValidationError("Describe el ingreso (mínimo 3 caracteres).")
        return concepto


class PresupuestoForm(forms.ModelForm):
    class Meta:
        model = Presupuesto
        fields = ["tipo", "monto", "fecha_inicio"]
        widgets = {
            "fecha_inicio": forms.DateInput(attrs={"type": "date"}),
            "monto": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
        }

    def clean_monto(self):
        monto = self.cleaned_data["monto"]
        if monto is None or monto <= 0:
            raise forms.ValidationError("El monto del presupuesto debe ser mayor que cero.")
        return monto

    def clean_fecha_inicio(self):
        fecha = self.cleaned_data["fecha_inicio"]
        if fecha and fecha > timezone.localdate() + timedelta(days=366):
            raise forms.ValidationError("La fecha de inicio es demasiado lejana.")
        return fecha
