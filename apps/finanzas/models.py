"""Finanzas: gastos, compras menores y presupuestos."""
import calendar
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q, Sum
from django.utils import timezone


# Categorías de gasto pensadas para un negocio de repostería.
# Se usan como `choices` para que cualquier formulario (web o API) las muestre
# como lista desplegable y valide valores permitidos.
CATEGORIAS_GASTO = [
    ("Nómina / Pagos de nómina", "Nómina / Pagos de nómina"),
    ("Servicios públicos (luz, agua, gas, internet)", "Servicios públicos (luz, agua, gas, internet)"),
    ("Insumos y materia prima de repostería", "Insumos y materia prima de repostería"),
    ("Empaques, cajas y desechables", "Empaques, cajas y desechables"),
    ("Mantenimiento y utensilios / equipos", "Mantenimiento y utensilios / equipos"),
    ("Transporte, domicilios y logística", "Transporte, domicilios y logística"),
    ("Limpieza y desinfección", "Limpieza y desinfección"),
    ("Marketing, publicidad y empaque promocional", "Marketing, publicidad y empaque promocional"),
    ("Gastos operativos / menores varios", "Gastos operativos / menores varios"),
]

CATEGORIA_GASTO_DEFECTO = "Gastos operativos / menores varios"


class Gasto(models.Model):
    id_gasto = models.BigAutoField(primary_key=True)
    descripcion = models.CharField("descripción", max_length=200)
    categoria = models.CharField(
        "categoría", max_length=80, choices=CATEGORIAS_GASTO,
        default=CATEGORIA_GASTO_DEFECTO, db_index=True,
    )
    fecha = models.DateField("fecha", default=date.today, db_index=True)
    monto = models.DecimalField(
        "monto", max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    # Campo histórico del proyecto Java. El descuento real del presupuesto se
    # calcula con los gastos y compras del periodo (ver Presupuesto.gasto_real).
    presupuesto = models.DecimalField(
        "presupuesto histórico", max_digits=12, decimal_places=2, default=0,
        validators=[MinValueValidator(0)],
        help_text="Campo informativo heredado; no se usa para calcular el saldo.",
    )
    emprendedor = models.ForeignKey(
        "usuarios.Emprendedor",
        on_delete=models.PROTECT,
        related_name="gastos",
        db_column="id_emprendedor",
        verbose_name="emprendedor",
    )

    class Meta:
        db_table = "gasto"
        verbose_name = "gasto"
        verbose_name_plural = "gastos"
        ordering = ["-fecha", "-id_gasto"]
        constraints = [
            models.CheckConstraint(check=Q(monto__gte=0), name="gasto_monto_no_negativo"),
            models.CheckConstraint(check=Q(presupuesto__gte=0), name="gasto_presupuesto_no_negativo"),
        ]
        indexes = [models.Index(fields=["fecha", "categoria"], name="idx_gasto_fecha_categoria")]

    def __str__(self) -> str:
        return f"{self.descripcion} - {self.monto}"

    @property
    def diferencia(self) -> Decimal:
        return (self.monto or Decimal("0")) - (self.presupuesto or Decimal("0"))

    def clean(self):
        if self.monto is not None and self.monto < 0:
            raise ValidationError({"monto": "El monto no puede ser negativo."})


class ComprasMenores(models.Model):
    id_compra = models.BigAutoField(primary_key=True)
    descripcion = models.CharField("descripción", max_length=200)
    fecha = models.DateField("fecha", default=date.today, db_index=True)
    monto = models.DecimalField(
        "monto", max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    emprendedor = models.ForeignKey(
        "usuarios.Emprendedor",
        on_delete=models.PROTECT,
        related_name="compras_menores",
        db_column="id_emprendedor",
        verbose_name="emprendedor",
    )
    categoria_gasto = models.CharField(
        "categoría del gasto", max_length=80, choices=CATEGORIAS_GASTO,
        default=CATEGORIA_GASTO_DEFECTO, db_index=True,
    )
    # Categoría de catálogo heredada (clasificación del insumo comprado).
    # Se conserva por compatibilidad histórica; la UI usa `categoria_gasto`.
    categoria = models.ForeignKey(
        "catalogo.Categoria",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="compras_menores",
        db_column="id_categoria",
        verbose_name="categoría de catálogo (histórica)",
    )

    class Meta:
        db_table = "compras_menores"
        verbose_name = "compra menor"
        verbose_name_plural = "compras menores"
        ordering = ["-fecha", "-id_compra"]
        constraints = [
            models.CheckConstraint(check=Q(monto__gte=0), name="compra_monto_no_negativo"),
        ]

    def __str__(self) -> str:
        return f"{self.descripcion} - {self.monto}"


class Presupuesto(models.Model):
    TIPO_DIARIO = "diario"
    TIPO_SEMANAL = "semanal"
    TIPO_MENSUAL = "mensual"
    TIPO_ANUAL = "anual"
    TIPOS = [
        (TIPO_DIARIO, "Diario"),
        (TIPO_SEMANAL, "Semanal"),
        (TIPO_MENSUAL, "Mensual"),
        (TIPO_ANUAL, "Anual"),
    ]

    id_presupuesto = models.BigAutoField(primary_key=True)
    emprendedor = models.ForeignKey(
        "usuarios.Emprendedor",
        on_delete=models.CASCADE,
        related_name="presupuestos",
        db_column="id_emprendedor",
        verbose_name="emprendedor",
    )
    tipo = models.CharField("tipo", max_length=10, choices=TIPOS, default=TIPO_MENSUAL)
    monto = models.DecimalField(
        "monto", max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    fecha_inicio = models.DateField("fecha de inicio", default=date.today)
    activo = models.BooleanField("activo", default=True, db_index=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "presupuesto"
        verbose_name = "presupuesto"
        verbose_name_plural = "presupuestos"
        ordering = ["tipo", "-creado_en"]
        constraints = [
            models.CheckConstraint(check=Q(monto__gte=0), name="presupuesto_monto_no_negativo"),
        ]

    def __str__(self) -> str:
        return f"Presupuesto {self.tipo} - {self.monto}"

    def _sumar_periodo(self, valor: date) -> date:
        if self.tipo == self.TIPO_DIARIO:
            return valor + timedelta(days=1)
        if self.tipo == self.TIPO_SEMANAL:
            return valor + timedelta(weeks=1)
        if self.tipo == self.TIPO_ANUAL:
            try:
                return valor.replace(year=valor.year + 1)
            except ValueError:  # 29 de febrero
                return valor.replace(year=valor.year + 1, day=28)
        # mensual
        anio, mes = valor.year, valor.month + 1
        if mes > 12:
            anio, mes = anio + 1, 1
        dia = min(valor.day, calendar.monthrange(anio, mes)[1])
        return date(anio, mes, dia)

    def rango_actual(self, hoy: date | None = None) -> tuple[date, date]:
        """Rango [inicio, fin] del periodo vigente más cercano a hoy (port de rangoActual)."""
        hoy = hoy or timezone.localdate()
        cursor = self.fecha_inicio
        # Avanza periodos completos hasta encontrar el que contiene a hoy.
        while self._sumar_periodo(cursor) <= hoy:
            cursor = self._sumar_periodo(cursor)
        fin = self._sumar_periodo(cursor) - timedelta(days=1)
        return cursor, fin

    def gasto_real(self, hoy: date | None = None) -> Decimal:
        inicio, fin = self.rango_actual(hoy)
        gastos = (
            Gasto.objects.filter(
                emprendedor_id=self.emprendedor_id, fecha__range=(inicio, fin)
            ).aggregate(total=Sum("monto"))["total"]
            or Decimal("0")
        )
        compras = (
            ComprasMenores.objects.filter(
                emprendedor_id=self.emprendedor_id, fecha__range=(inicio, fin)
            ).aggregate(total=Sum("monto"))["total"]
            or Decimal("0")
        )
        return gastos + compras

    def porcentaje_usado(self, hoy: date | None = None) -> Decimal:
        if not self.monto or self.monto <= 0:
            return Decimal("0.0")
        return (self.gasto_real(hoy) * Decimal("100") / self.monto).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )

    def saldo_disponible(self, hoy: date | None = None) -> Decimal:
        """Presupuesto menos gastos/compras del periodo (puede ser negativo)."""
        return (self.monto or Decimal("0")) - self.gasto_real(hoy)

    def disponible(self, hoy: date | None = None) -> Decimal:
        """Saldo disponible acotado a cero para mostrar en indicadores."""
        return max(self.saldo_disponible(hoy), Decimal("0"))

    def excedido(self, hoy: date | None = None) -> bool:
        return self.saldo_disponible(hoy) < 0
