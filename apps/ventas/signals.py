"""Señales que reemplazan los triggers MySQL del proyecto Java."""
import logging

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver
from django.utils import timezone

from apps.catalogo.models import Producto
from apps.ventas.models import DetalleVenta, Ingreso

logger = logging.getLogger(__name__)


@receiver(pre_save, sender=DetalleVenta)
def validar_detalle_antes_de_guardar(sender, instance: DetalleVenta, **kwargs):
    """Valida stock/caducidad antes del INSERT (equivale a las validaciones del servicio Java)."""
    if not instance._state.adding:
        return
    if not instance.producto_id:
        raise ValidationError({"producto": "El producto es obligatorio."})
    producto = Producto.objects.get(pk=instance.producto_id)
    if instance.cantidad is None or instance.cantidad <= 0:
        raise ValidationError({"cantidad": "La cantidad debe ser mayor que cero."})
    if producto.fecha_caducidad and producto.fecha_caducidad < timezone.localdate():
        raise ValidationError(
            {"producto": f"{producto.descripcion} está vencido desde {producto.fecha_caducidad}."}
        )
    if producto.stock < instance.cantidad:
        raise ValidationError(
            {"cantidad": f"Stock insuficiente para {producto.descripcion} (disponible: {producto.stock})."}
        )
    if not instance.precio_unitario:
        instance.precio_unitario = producto.precio


@receiver(post_save, sender=DetalleVenta)
def descontar_stock_y_generar_ingreso(sender, instance: DetalleVenta, created: bool, **kwargs):
    """Equivale a trg_descontar_stock + trg_ingreso_por_venta."""
    if not created:
        return

    # UPDATE atómico con guarda de stock: evita sobreventa por concurrencia.
    actualizados = Producto.objects.filter(
        pk=instance.producto_id, stock__gte=instance.cantidad
    ).update(stock=F("stock") - instance.cantidad)
    if actualizados == 0:
        raise ValidationError(
            {"cantidad": f"Stock insuficiente para {instance.producto.descripcion}."}
        )

    Ingreso.objects.create(
        fecha=instance.venta.fecha,
        monto=instance.subtotal,
        concepto="Venta automática",
        producto_id=instance.producto_id,
        detalle_venta=instance,
    )
    logger.info(
        "Detalle %s: stock descontado (%s) e ingreso generado por %s",
        instance.pk,
        instance.cantidad,
        instance.subtotal,
    )


@receiver(post_delete, sender=DetalleVenta)
def restaurar_stock_al_eliminar_detalle(sender, instance: DetalleVenta, **kwargs):
    """Equivale a trg_restaurar_stock_venta (también se dispara en cascada al borrar la venta)."""
    if not instance.producto_id:
        return
    # Si la venta fue cancelada, el stock ya se restauró una sola vez.
    venta = getattr(instance, "venta", None)
    if venta is not None and venta.estado == venta.ESTADO_CANCELADO and venta.stock_restaurado:
        return
    with transaction.atomic():
        Producto.objects.filter(pk=instance.producto_id).update(stock=F("stock") + instance.cantidad)
    logger.info("Detalle %s eliminado: stock restaurado (%s).", instance.pk, instance.cantidad)
