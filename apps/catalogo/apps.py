from django.apps import AppConfig


class CatalogoConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.catalogo'
    verbose_name = 'catalogo'

    def ready(self):
        # Registrar señales de recálculo de costos una sola vez al arrancar.
        from apps.catalogo import signals  # noqa: F401
