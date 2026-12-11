"""Señales que mantienen actualizada la caché de costos del catálogo."""
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from apps.catalogo.models import Ingrediente, RecetaIngrediente
from apps.catalogo.services import recalcular_costos


@receiver([post_save, post_delete], sender=RecetaIngrediente)
def recalcular_por_receta(sender, instance, **kwargs):
    if instance.producto_id:
        recalcular_costos(instance.producto_id)


@receiver(post_save, sender=Ingrediente)
def recalcular_por_precio(sender, instance, **kwargs):
    ids = (
        RecetaIngrediente.objects.filter(ingrediente_id=instance.pk)
        .values_list("producto_id", flat=True)
        .distinct()
    )
    for producto_id in ids:
        recalcular_costos(producto_id)
