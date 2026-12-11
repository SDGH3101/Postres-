"""Adaptador OPCIONAL a API nutricional (Open Food Facts).

El sistema funciona sin internet usando la tabla local de `Ingrediente`.
Este módulo solo se emplea si se decide completar datos ausentes de forma remota.
"""
from __future__ import annotations

import json
from urllib.parse import urlencode
from urllib.request import urlopen

from apps.catalogo.services import NUTRIENTES

BASE_URL = "https://world.openfoodfacts.org/cgi/search.pl"


def buscar(nombre: str, timeout: int = 5) -> dict | None:
    """Devuelve nutrientes por 100 g o None si no hay datos/red."""
    query = urlencode(
        {
            "search_terms": nombre,
            "search_simple": 1,
            "action": "process",
            "json": 1,
            "page_size": 1,
        }
    )
    try:
        with urlopen(f"{BASE_URL}?{query}", timeout=timeout) as respuesta:
            datos = json.load(respuesta)
    except (OSError, ValueError, json.JSONDecodeError):
        return None

    productos = datos.get("products") or []
    if not productos:
        return None

    nutrientes = productos[0].get("nutriments") or {}
    resultado = {}
    for clave in NUTRIENTES:
        clave_remota = "energy-kcal_100g" if clave == "calorias" else f"{clave}_100g"
        valor = nutrientes.get(clave_remota)
        if valor is not None:
            resultado[clave] = valor
    return resultado or None


def completar_desde_api(ingrediente, timeout: int = 5) -> dict:
    """Rellena únicamente los campos nutricionales que estén en cero."""
    datos = buscar(ingrediente.nombre, timeout=timeout)
    if not datos:
        return {"actualizado": False, "motivo": "Sin datos remotos"}

    campos = []
    for clave, valor in datos.items():
        if getattr(ingrediente, clave) == 0:
            setattr(ingrediente, clave, valor)
            campos.append(clave)
    if campos:
        ingrediente.save(update_fields=campos)
    return {"actualizado": bool(campos), "campos": campos}
