from django.apps import AppConfig


class VentasConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.ventas'
    verbose_name = 'ventas'

    def ready(self):
        # Registra las señales que sustituyen los triggers de la base de datos.
        from apps.ventas import signals  # noqa: F401
