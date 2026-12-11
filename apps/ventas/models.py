"""Ventas multi-producto, detalle e ingresos automáticos.

Los triggers MySQL del proyecto Java (`trg_descontar_stock`,
`trg_ingreso_por_venta`, `trg_restaurar_stock_venta`) se reemplazan por
señales de Django dentro de la misma transacción, manteniendo la lógica de
negocio en Python y no en la base de datos.
"""
from datetime import date

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class Venta(models.Model):
    MEDIO_EFECTIVO = "efectivo"
    MEDIO_NEQUI = "transferencia_nequi"
    MEDIO_DAVIPLATA = "transferencia_daviplata"
    MEDIO_BANCO = "transferencia_bancaria"
    MEDIO_TARJETA_CREDITO = "tarjeta_credito"
    MEDIO_TARJETA_DEBITO = "tarjeta_debito"
    MEDIOS_PAGO = [
        (MEDIO_EFECTIVO, "Efectivo"),
        (MEDIO_NEQUI, "Transferencia Nequi"),
        (MEDIO_DAVIPLATA, "Transferencia Daviplata"),
        (MEDIO_BANCO, "Transferencia bancaria"),
        (MEDIO_TARJETA_CREDITO, "Tarjeta de crédito"),
        (MEDIO_TARJETA_DEBITO, "Tarjeta de débito"),
    ]

    ESTADO_PENDIENTE = "pendiente"
    ESTADO_PAGADO = "pagado"
    ESTADO_ENTREGADO = "entregado"
    ESTADO_CANCELADO = "cancelado"
    ESTADOS = [
        (ESTADO_PENDIENTE, "Pendiente"),
        (ESTADO_PAGADO, "Pagado"),
        (ESTADO_ENTREGADO, "Entregado"),
        (ESTADO_CANCELADO, "Cancelado"),
    ]

    id_venta = models.BigAutoField(primary_key=True)
    fecha = models.DateField("fecha", default=date.today, db_index=True)
    total = models.DecimalField(
        "total", max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    medio_pago = models.CharField("medio de pago", max_length=30, choices=MEDIOS_PAGO, default=MEDIO_EFECTIVO)
    estado = models.CharField("estado", max_length=20, choices=ESTADOS, default=ESTADO_PAGADO, db_index=True)
    empleado = models.ForeignKey(
        "usuarios.Empleado",
        on_delete=models.PROTECT,
        related_name="ventas",
        db_column="id_empleado",
        verbose_name="empleado responsable",
    )
    cliente = models.ForeignKey(
        "usuarios.Cliente",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="compras",
        db_column="id_cliente",
        verbose_name="cliente (histórico)",
    )
    # Nombre capturado manualmente al registrar la venta (texto libre).
    # El FK se conserva solo para ventas históricas ya registradas.
    cliente_nombre = models.CharField("nombre del cliente", max_length=100, blank=True, default="")
    stock_restaurado = models.BooleanField(default=False, editable=False)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "venta"
        verbose_name = "venta"
        verbose_name_plural = "ventas"
        ordering = ["-fecha", "-id_venta"]
        constraints = [
            models.CheckConstraint(check=Q(total__gte=0), name="venta_total_no_negativo"),
        ]
        indexes = [
            models.Index(fields=["fecha", "estado"], name="idx_venta_fecha_estado"),
            models.Index(fields=["medio_pago"], name="idx_venta_medio_pago"),
        ]

    def __str__(self) -> str:
        return f"Venta #{self.id_venta} - {self.fecha}"

    def clean(self):
        if self.fecha and self.fecha > timezone.localdate():
            raise ValidationError({"fecha": "La fecha de la venta no puede ser futura."})
        if self.total is not None and self.total < 0:
            raise ValidationError({"total": "El total no puede ser negativo."})

    @property
    def nombre_cliente(self) -> str:
        """Nombre a mostrar: captura manual, perfil histórico o mostrador."""
        if self.cliente_nombre:
            return self.cliente_nombre
        if self.cliente_id and self.cliente and self.cliente.usuario:
            return self.cliente.usuario.nombre
        return "Venta de mostrador"

    @property
    def cantidad_items(self) -> int:
        return sum(d.cantidad for d in self.detalles.all())

    @property
    def resumen_productos(self) -> str:
        return ", ".join(f"{d.producto.descripcion} x{d.cantidad}" for d in self.detalles.all())


class DetalleVenta(models.Model):
    id_detalle_venta = models.BigAutoField(primary_key=True)
    venta = models.ForeignKey(
        Venta,
        on_delete=models.CASCADE,
        related_name="detalles",
        db_column="id_venta",
        verbose_name="venta",
    )
    producto = models.ForeignKey(
        "catalogo.Producto",
        on_delete=models.PROTECT,
        related_name="detalles_venta",
        db_column="id_producto",
        verbose_name="producto",
    )
    cantidad = models.PositiveIntegerField("cantidad", default=1, validators=[MinValueValidator(1)])
    precio_unitario = models.DecimalField(
        "precio unitario", max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    subtotal = models.DecimalField(
        "subtotal", max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )

    class Meta:
        db_table = "detalle_venta"
        verbose_name = "detalle de venta"
        verbose_name_plural = "detalles de venta"
        ordering = ["id_detalle_venta"]
        constraints = [
            models.CheckConstraint(check=Q(cantidad__gt=0), name="detalle_cantidad_positiva"),
            models.CheckConstraint(check=Q(subtotal__gte=0), name="detalle_subtotal_no_negativo"),
        ]

    def __str__(self) -> str:
        return f"{self.producto} x{self.cantidad}"

    def clean(self):
        if self.cantidad is not None and self.cantidad <= 0:
            raise ValidationError({"cantidad": "La cantidad debe ser mayor que cero."})
        if self.precio_unitario is not None and self.precio_unitario < 0:
            raise ValidationError({"precio_unitario": "El precio unitario no puede ser negativo."})

    def save(self, *args, **kwargs):
        if self.precio_unitario is None and self.producto_id:
            self.precio_unitario = self.producto.precio
        if self.cantidad and self.precio_unitario is not None:
            self.subtotal = self.precio_unitario * self.cantidad
        super().save(*args, **kwargs)


class Ingreso(models.Model):
    id_ingreso = models.BigAutoField(primary_key=True)
    fecha = models.DateField("fecha", default=date.today, db_index=True)
    monto = models.DecimalField(
        "monto", max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    concepto = models.CharField("concepto", max_length=200, blank=True, default="")
    producto = models.ForeignKey(
        "catalogo.Producto",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ingresos",
        db_column="id_producto",
    )
    detalle_venta = models.OneToOneField(
        DetalleVenta,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="ingreso",
        db_column="id_detalle_venta",
    )

    class Meta:
        db_table = "ingreso"
        verbose_name = "ingreso"
        verbose_name_plural = "ingresos"
        ordering = ["-fecha", "-id_ingreso"]

    def __str__(self) -> str:
        return f"Ingreso #{self.id_ingreso} - {self.monto}"
