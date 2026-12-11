"""Carga materias primas y recetas iniciales para los productos del catálogo.

Crea un inventario base de insumos de repostería (con precio, stock y tabla
nutricional) y asigna recetas a los productos de demostración para que el
costo de producción, el costo por porción y el margen se calculen solos.

Uso:
    python manage.py cargar_recetas_iniciales
    python manage.py cargar_recetas_iniciales --reemplazar   # sobrescribe recetas
"""
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.catalogo.models import Ingrediente, Producto
from apps.catalogo.services import reemplazar_receta

# nombre, unidad, precio de compra, stock actual, stock mínimo, especificaciones
# y tabla nutricional por 100 g / 100 ml / 100 unidades base.
INGREDIENTES = [
    {
        "nombre": "Harina de trigo", "unidad": "kg", "precio_unitario": "4500",
        "stock_actual": "25", "stock_minimo": "5", "descripcion": "Harina de trigo todo uso",
        "calorias": "364", "azucares": "1", "grasas": "1", "carbohidratos": "76", "proteinas": "10",
    },
    {
        "nombre": "Azúcar blanca", "unidad": "kg", "precio_unitario": "4200",
        "stock_actual": "20", "stock_minimo": "5", "descripcion": "Azúcar refinada",
        "calorias": "400", "azucares": "100", "grasas": "0", "carbohidratos": "100", "proteinas": "0",
    },
    {
        "nombre": "Azúcar glas", "unidad": "kg", "precio_unitario": "6500",
        "stock_actual": "3", "stock_minimo": "1", "descripcion": "Azúcar pulverizada",
        "calorias": "389", "azucares": "99", "grasas": "0", "carbohidratos": "99", "proteinas": "0",
    },
    {
        "nombre": "Mantequilla", "unidad": "kg", "precio_unitario": "22000",
        "stock_actual": "8", "stock_minimo": "2", "descripcion": "Mantequilla sin sal",
        "calorias": "717", "azucares": "0.1", "grasas": "81", "carbohidratos": "0.1", "proteinas": "0.9",
    },
    {
        "nombre": "Huevos", "unidad": "und", "precio_unitario": "500",
        "stock_actual": "120", "stock_minimo": "24", "descripcion": "Huevo AA",
        # Valores por 100 unidades (≈ 50 g por huevo).
        "calorias": "7800", "azucares": "50", "grasas": "550", "carbohidratos": "50", "proteinas": "650",
    },
    {
        "nombre": "Leche entera", "unidad": "L", "precio_unitario": "4200",
        "stock_actual": "12", "stock_minimo": "3", "descripcion": "Leche entera líquida",
        "calorias": "61", "azucares": "4.8", "grasas": "3.3", "carbohidratos": "4.8", "proteinas": "3.2",
    },
    {
        "nombre": "Crema de leche", "unidad": "L", "precio_unitario": "12000",
        "stock_actual": "6", "stock_minimo": "2", "descripcion": "Crema para batir",
        "calorias": "340", "azucares": "3", "grasas": "36", "carbohidratos": "3", "proteinas": "2",
    },
    {
        "nombre": "Leche condensada", "unidad": "kg", "precio_unitario": "8500",
        "stock_actual": "5", "stock_minimo": "1", "descripcion": "Leche condensada azucarada",
        "calorias": "321", "azucares": "55", "grasas": "9", "carbohidratos": "55", "proteinas": "8",
    },
    {
        "nombre": "Leche evaporada", "unidad": "kg", "precio_unitario": "7000",
        "stock_actual": "4", "stock_minimo": "1", "descripcion": "Leche evaporada",
        "calorias": "134", "azucares": "10", "grasas": "7", "carbohidratos": "10", "proteinas": "7",
    },
    {
        "nombre": "Queso crema", "unidad": "kg", "precio_unitario": "18000",
        "stock_actual": "4", "stock_minimo": "1", "descripcion": "Queso crema para cheesecake",
        "calorias": "342", "azucares": "4", "grasas": "34", "carbohidratos": "4", "proteinas": "6",
    },
    {
        "nombre": "Chocolate oscuro", "unidad": "kg", "precio_unitario": "28000",
        "stock_actual": "5", "stock_minimo": "1", "descripcion": "Chocolate semiamargo 60%",
        "calorias": "546", "azucares": "48", "grasas": "31", "carbohidratos": "61", "proteinas": "5",
    },
    {
        "nombre": "Cacao en polvo", "unidad": "kg", "precio_unitario": "24000",
        "stock_actual": "2", "stock_minimo": "0.5", "descripcion": "Cacao sin azúcar",
        "calorias": "228", "azucares": "1.8", "grasas": "14", "carbohidratos": "58", "proteinas": "20",
    },
    {
        "nombre": "Fresas", "unidad": "kg", "precio_unitario": "9000",
        "stock_actual": "6", "stock_minimo": "2", "descripcion": "Fresa fresca",
        "calorias": "32", "azucares": "4.9", "grasas": "0.3", "carbohidratos": "7.7", "proteinas": "0.7",
    },
    {
        "nombre": "Maracuyá", "unidad": "kg", "precio_unitario": "6000",
        "stock_actual": "4", "stock_minimo": "1", "descripcion": "Fruta de maracuyá",
        "calorias": "97", "azucares": "11", "grasas": "0.7", "carbohidratos": "23", "proteinas": "2.2",
    },
    {
        "nombre": "Frutos rojos", "unidad": "kg", "precio_unitario": "12000",
        "stock_actual": "3", "stock_minimo": "1", "descripcion": "Mezcla de frutos rojos",
        "calorias": "43", "azucares": "7", "grasas": "0.4", "carbohidratos": "10", "proteinas": "1",
    },
    {
        "nombre": "Coco rallado", "unidad": "kg", "precio_unitario": "11000",
        "stock_actual": "3", "stock_minimo": "1", "descripcion": "Coco deshidratado rallado",
        "calorias": "660", "azucares": "7", "grasas": "65", "carbohidratos": "24", "proteinas": "7",
    },
    {
        "nombre": "Avena", "unidad": "kg", "precio_unitario": "5500",
        "stock_actual": "8", "stock_minimo": "2", "descripcion": "Avena en hojuelas",
        "calorias": "389", "azucares": "1", "grasas": "7", "carbohidratos": "66", "proteinas": "17",
    },
    {
        "nombre": "Nuez", "unidad": "kg", "precio_unitario": "32000",
        "stock_actual": "2", "stock_minimo": "0.5", "descripcion": "Nuez picada",
        "calorias": "654", "azucares": "2.6", "grasas": "65", "carbohidratos": "14", "proteinas": "15",
    },
    {
        "nombre": "Esencia de vainilla", "unidad": "L", "precio_unitario": "45000",
        "stock_actual": "1", "stock_minimo": "0.25", "descripcion": "Extracto de vainilla",
        "calorias": "288", "azucares": "13", "grasas": "0", "carbohidratos": "13", "proteinas": "0",
    },
    {
        "nombre": "Café molido", "unidad": "kg", "precio_unitario": "18000",
        "stock_actual": "2", "stock_minimo": "0.5", "descripcion": "Café tostado y molido",
        "calorias": "350", "azucares": "0", "grasas": "17", "carbohidratos": "0", "proteinas": "12",
    },
    {
        "nombre": "Limón", "unidad": "und", "precio_unitario": "300",
        "stock_actual": "80", "stock_minimo": "20", "descripcion": "Limón tahití",
        # Valores por 100 unidades.
        "calorias": "2900", "azucares": "250", "grasas": "30", "carbohidratos": "930", "proteinas": "110",
    },
    {
        "nombre": "Harina de almendra", "unidad": "kg", "precio_unitario": "30000",
        "stock_actual": "2", "stock_minimo": "0.5", "descripcion": "Almendra molida fina",
        "calorias": "579", "azucares": "4", "grasas": "50", "carbohidratos": "22", "proteinas": "21",
    },
    {
        "nombre": "Polvo para hornear", "unidad": "kg", "precio_unitario": "12000",
        "stock_actual": "1.5", "stock_minimo": "0.3", "descripcion": "Levadura química",
        "calorias": "53", "azucares": "0", "grasas": "0", "carbohidratos": "28", "proteinas": "0",
    },
    {
        "nombre": "Gelatina sin sabor", "unidad": "kg", "precio_unitario": "60000",
        "stock_actual": "0.5", "stock_minimo": "0.1", "descripcion": "Gelatina neutra en polvo",
        "calorias": "335", "azucares": "0", "grasas": "0", "carbohidratos": "0", "proteinas": "85",
    },
    {
        "nombre": "Colorante vegetal", "unidad": "L", "precio_unitario": "25000",
        "stock_actual": "0.5", "stock_minimo": "0.1", "descripcion": "Colorante alimentario",
        "calorias": "0", "azucares": "0", "grasas": "0", "carbohidratos": "0", "proteinas": "0",
    },
    {
        "nombre": "Agua potable", "unidad": "L", "precio_unitario": "100",
        "stock_actual": "50", "stock_minimo": "10", "descripcion": "Agua para preparaciones",
        "calorias": "0", "azucares": "0", "grasas": "0", "carbohidratos": "0", "proteinas": "0",
    },
    {
        "nombre": "Arroz", "unidad": "kg", "precio_unitario": "5200",
        "stock_actual": "10", "stock_minimo": "2", "descripcion": "Arroz blanco",
        "calorias": "365", "azucares": "0.1", "grasas": "0.7", "carbohidratos": "80", "proteinas": "7",
    },
    {
        "nombre": "Canela en polvo", "unidad": "kg", "precio_unitario": "30000",
        "stock_actual": "0.5", "stock_minimo": "0.1", "descripcion": "Canela molida",
        "calorias": "247", "azucares": "0.2", "grasas": "1.2", "carbohidratos": "81", "proteinas": "4",
    },
]

# product descripción -> (porciones, [(ingrediente, cantidad en su unidad), ...])
RECETAS = {
    "Torta de Chocolate": (12, [
        ("Harina de trigo", "0.5"), ("Azúcar blanca", "0.4"), ("Mantequilla", "0.25"),
        ("Huevos", "6"), ("Leche entera", "0.3"), ("Chocolate oscuro", "0.3"),
        ("Cacao en polvo", "0.05"), ("Polvo para hornear", "0.01"),
        ("Esencia de vainilla", "0.005"),
    ]),
    "Cupcakes x6": (6, [
        ("Harina de trigo", "0.25"), ("Azúcar blanca", "0.2"), ("Mantequilla", "0.15"),
        ("Huevos", "3"), ("Leche entera", "0.15"), ("Azúcar glas", "0.08"),
        ("Esencia de vainilla", "0.004"), ("Polvo para hornear", "0.008"),
    ]),
    "Cheesecake de Fresas": (10, [
        ("Queso crema", "0.8"), ("Leche condensada", "0.4"), ("Huevos", "4"),
        ("Fresas", "0.4"), ("Mantequilla", "0.1"), ("Harina de trigo", "0.2"),
        ("Azúcar blanca", "0.15"), ("Gelatina sin sabor", "0.01"),
    ]),
    "Macarons x12": (12, [
        ("Harina de almendra", "0.3"), ("Azúcar glas", "0.3"), ("Huevos", "4"),
        ("Azúcar blanca", "0.2"), ("Colorante vegetal", "0.002"),
        ("Chocolate oscuro", "0.2"), ("Crema de leche", "0.08"),
    ]),
    "Brownie de Nuez": (12, [
        ("Chocolate oscuro", "0.3"), ("Mantequilla", "0.2"), ("Azúcar blanca", "0.3"),
        ("Huevos", "4"), ("Harina de trigo", "0.2"), ("Nuez", "0.15"),
        ("Cacao en polvo", "0.03"),
    ]),
    "Torta de Tres Leches": (12, [
        ("Harina de trigo", "0.4"), ("Azúcar blanca", "0.3"), ("Huevos", "6"),
        ("Leche entera", "0.2"), ("Leche condensada", "0.3"), ("Leche evaporada", "0.3"),
        ("Crema de leche", "0.3"), ("Esencia de vainilla", "0.005"),
        ("Polvo para hornear", "0.01"),
    ]),
    "Limonada Natural": (4, [
        ("Limón", "8"), ("Azúcar blanca", "0.15"), ("Agua potable", "1"),
    ]),
    "Café con Leche": (4, [
        ("Café molido", "0.05"), ("Leche entera", "0.6"), ("Azúcar blanca", "0.05"),
        ("Agua potable", "0.5"),
    ]),
    "Galletas de Avena x8": (8, [
        ("Avena", "0.3"), ("Harina de trigo", "0.2"), ("Mantequilla", "0.15"),
        ("Azúcar blanca", "0.15"), ("Huevos", "2"), ("Esencia de vainilla", "0.003"),
        ("Polvo para hornear", "0.006"),
    ]),
    "Mousse de Maracuyá": (8, [
        ("Maracuyá", "0.4"), ("Crema de leche", "0.4"), ("Leche condensada", "0.25"),
        ("Gelatina sin sabor", "0.01"), ("Azúcar blanca", "0.1"),
    ]),
    "Trufas de Coco x6": (6, [
        ("Chocolate oscuro", "0.25"), ("Crema de leche", "0.12"),
        ("Coco rallado", "0.15"), ("Mantequilla", "0.03"),
    ]),
    "Aromática de Frutos Rojos": (4, [
        ("Frutos rojos", "0.2"), ("Azúcar blanca", "0.08"), ("Agua potable", "1"),
    ]),
    "Arroz de leche": (8, [
        ("Arroz", "0.3"), ("Leche entera", "1.2"), ("Leche condensada", "0.2"),
        ("Azúcar blanca", "0.15"), ("Mantequilla", "0.03"), ("Canela en polvo", "0.005"),
    ]),
}


class Command(BaseCommand):
    help = "Carga materias primas y recetas iniciales para los productos del catálogo."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reemplazar",
            action="store_true",
            help="Sobrescribe las recetas de los productos que ya tengan una.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        reemplazar = options["reemplazar"]
        ingredientes = self._cargar_ingredientes()
        recetas_creadas = self._cargar_recetas(ingredientes, reemplazar)
        self.stdout.write("")
        self.stdout.write(
            self.style.SUCCESS(
                f"Listo: {len(ingredientes)} materias primas disponibles y "
                f"{recetas_creadas} receta(s) cargada(s)."
            )
        )

    # ------------------------------------------------------------------
    def _cargar_ingredientes(self) -> dict[str, Ingrediente]:
        mapa: dict[str, Ingrediente] = {}
        nuevos = 0
        for datos in INGREDIENTES:
            datos = dict(datos)
            nombre = datos.pop("nombre")
            valores = {
                clave: Decimal(valor) if clave not in ("unidad", "descripcion") else valor
                for clave, valor in datos.items()
            }
            ingrediente, creado = Ingrediente.objects.get_or_create(
                nombre=nombre, defaults=valores
            )
            if creado:
                nuevos += 1
            mapa[nombre] = ingrediente
        self.stdout.write(f"  + Materias primas: {nuevos} nuevas, {len(mapa)} en total")
        return mapa

    def _cargar_recetas(self, ingredientes: dict[str, Ingrediente], reemplazar: bool) -> int:
        creadas = 0
        for descripcion, (porciones, items) in RECETAS.items():
            producto = Producto.objects.filter(descripcion__iexact=descripcion).first()
            if producto is None:
                self.stdout.write(
                    self.style.WARNING(f"  ! Producto no encontrado, se omite: {descripcion}")
                )
                continue
            if producto.receta_ingredientes.exists() and not reemplazar:
                continue
            if producto.porciones != porciones:
                producto.porciones = porciones
                producto.save(update_fields=["porciones"])
            reemplazar_receta(
                producto,
                [
                    {"ingrediente_id": ingredientes[nombre].pk, "cantidad": Decimal(cantidad)}
                    for nombre, cantidad in items
                ],
            )
            creadas += 1
            self.stdout.write(
                f"  + Receta de {descripcion}: {len(items)} ingredientes, {porciones} porciones"
            )
        return creadas
