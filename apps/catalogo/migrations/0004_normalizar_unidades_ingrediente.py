"""Normaliza unidades heredadas de materias primas ("u" -> "und")."""
from django.db import migrations


def normalizar_unidades(apps, schema_editor):
    Ingrediente = apps.get_model("catalogo", "Ingrediente")
    Ingrediente.objects.filter(unidad="u").update(unidad="und")


def revertir(apps, schema_editor):
    # No se revierte: "und" es la unidad canónica actual.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("catalogo", "0003_ingrediente_descripcion_ingrediente_stock_actual_and_more"),
    ]

    operations = [
        migrations.RunPython(normalizar_unidades, revertir),
    ]
