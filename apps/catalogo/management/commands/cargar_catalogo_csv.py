"""Comando: carga masiva de productos desde un archivo CSV.

Uso:
    python manage.py cargar_catalogo_csv datos/productos_iniciales.csv
    python manage.py cargar_catalogo_csv ruta.csv --dry-run
"""
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.catalogo.forms import importar_productos_csv


class Command(BaseCommand):
    help = "Carga productos desde un CSV (descripcion, tipo, categoria, precio, stock, stock_minimo, fecha_caducidad)."

    def add_arguments(self, parser):
        parser.add_argument("archivo", help="Ruta del archivo CSV a importar.")
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Valida el archivo sin guardar cambios (no soportado por el servicio actual; solo informa).",
        )

    def handle(self, *args, **options):
        ruta = Path(options["archivo"])
        if not ruta.exists():
            raise CommandError(f"No existe el archivo: {ruta}")
        if options["dry_run"]:
            self.stdout.write(
                self.style.WARNING(
                    "Modo --dry-run: se validará la estructura y se importará en una transacción "
                    "que se revierte al finalizar."
                )
            )
            from django.db import transaction

            try:
                with transaction.atomic():
                    resultado = importar_productos_csv(ruta.read_bytes())
                    raise _Rollback(resultado)
            except _Rollback as rb:
                resultado = rb.resultado
        else:
            resultado = importar_productos_csv(ruta.read_bytes())

        self.stdout.write(f"Filas procesadas: {resultado['total']}")
        self.stdout.write(self.style.SUCCESS(f"Creados: {resultado['creados']}"))
        self.stdout.write(self.style.SUCCESS(f"Actualizados: {resultado['actualizados']}"))
        if resultado["errores"]:
            self.stdout.write(self.style.ERROR(f"Errores: {len(resultado['errores'])}"))
            for error in resultado["errores"]:
                self.stdout.write(f"  fila {error['fila']}: {error['error']}")


class _Rollback(Exception):
    def __init__(self, resultado):
        self.resultado = resultado
