"""Validación de imágenes del catálogo (JPG/PNG/WEBP)."""
from django.conf import settings
from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError


def validar_formato_imagen(value):
    """Valida formato y tamaño de un archivo subido o de un FieldFile."""
    if not value:
        return None
    try:
        limite = getattr(settings, "MAX_IMAGEN_BYTES", 5 * 1024 * 1024)
        if value.size > limite:
            raise ValidationError(f"La imagen supera el límite de {limite // 1024 // 1024} MB.")
        posicion = 0
        try:
            posicion = value.tell()
        except (AttributeError, OSError, ValueError):
            pass
        with Image.open(value) as imagen:
            formato = (imagen.format or "").upper()
        try:
            value.seek(posicion)
        except (AttributeError, OSError, ValueError):
            pass
    except ValidationError:
        raise
    except (UnidentifiedImageError, OSError, ValueError):
        raise ValidationError("El archivo no es una imagen válida.")

    permitidos = getattr(settings, "FORMATOS_IMAGEN_PERMITIDOS", ["JPEG", "PNG", "WEBP"])
    if formato not in permitidos:
        raise ValidationError(f"Formato '{formato}' no permitido. Usa JPG, PNG o WEBP.")
    return value
