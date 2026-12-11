"""Comando de gestión: recalcula costos de recetas y porciones.

Uso:
    manage.py recalcular_costos            # todos los productos
    manage.py recalcular_costos --producto 12
"""
from django.core.management.base import BaseCommand, CommandError

from apps.catalogo.models import Producto
from apps.catalogo.services import recalcular_costos, recalcular_todos_los_costos


class Command(BaseCommand):
    help = "Recalcula el costo total y el costo por porción de las recetas del catálogo."

    def add_arguments(self, parser):
        parser.add_argument(
            "--producto",
            type=int,
            help="ID del producto a recalcular. Si se omite, se recalculan todos.",
        )

    def handle(self, *args, **options):
        producto_id = options.get("producto")
        if producto_id:
            if not Producto.objects.filter(pk=producto_id).exists():
                raise CommandError(f"No existe un producto con id={producto_id}.")
            producto = recalcular_costos(producto_id)
            self.stdout.write(
                self.style.SUCCESS(
                    f"Producto #{producto_id} ({producto.descripcion}): "
                    f"receta ${producto.costo_receta} · porción ${producto.costo_por_porcion}"
                )
            )
            return

        productos = recalcular_todos_los_costos()
        self.stdout.write(
            self.style.SUCCESS(f"Costos recalculados para {len(productos)} producto(s).")
        )
