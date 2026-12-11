"""Pruebas de imágenes, receta, costos y nutrición del catálogo."""
from decimal import Decimal
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image
from rest_framework.test import APIClient

from apps.catalogo.models import ImagenProducto, Ingrediente, RecetaIngrediente
from apps.catalogo.services import (
    actualizar_precio,
    calcular_costo_receta,
    calcular_nutricion,
    reemplazar_receta,
)
from apps.core.testing import crear_producto, crear_usuario


def imagen_en_memoria(formato="PNG", nombre="postre.png"):
    buffer = BytesIO()
    Image.new("RGB", (12, 12), color=(220, 120, 160)).save(buffer, format=formato)
    return SimpleUploadedFile(nombre, buffer.getvalue(), content_type="image/png")


class RecetaCostosTests(TestCase):
    def setUp(self):
        self.producto = crear_producto(descripcion="Torta de prueba", precio="50000", stock=10)
        self.producto.porciones = 6
        self.producto.save(update_fields=["porciones"])

        self.harina = Ingrediente.objects.create(
            nombre="Harina", unidad="kg", precio_unitario=Decimal("1000"),
            calorias=350, azucares=1, grasas=1, carbohidratos=75, proteinas=10,
        )
        self.azucar = Ingrediente.objects.create(
            nombre="Azúcar", unidad="kg", precio_unitario=Decimal("2000"),
            calorias=400, azucares=100, grasas=0, carbohidratos=100, proteinas=0,
        )
        reemplazar_receta(
            self.producto,
            [
                {"ingrediente_id": self.harina.pk, "cantidad": Decimal("0.5")},
                {"ingrediente_id": self.azucar.pk, "cantidad": Decimal("0.2")},
            ],
        )

    def test_costo_receta_y_porcion(self):
        # Harina: 0.5 kg * $1000 = 500 ; Azúcar: 0.2 kg * $2000 = 400.
        self.assertEqual(calcular_costo_receta(self.producto), Decimal("900.00"))
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.costo_receta, Decimal("900.00"))
        self.assertEqual(self.producto.costo_por_porcion, Decimal("150.00"))
        self.assertEqual(self.producto.margen_por_porcion, Decimal("49850.00"))

    def test_recalculo_automatico_al_actualizar_precio(self):
        actualizar_precio(self.harina, Decimal("2000"))
        self.producto.refresh_from_db()
        # Harina: 0.5*2000=1000 + Azúcar: 400 => 1400 / 6 = 233.33
        self.assertEqual(self.producto.costo_receta, Decimal("1400.00"))
        self.assertEqual(self.producto.costo_por_porcion, Decimal("233.33"))
        self.harina.refresh_from_db()
        self.assertIsNotNone(self.harina.precio_actualizado_en)

    def test_recalculo_al_eliminar_ingrediente_de_receta(self):
        RecetaIngrediente.objects.filter(ingrediente=self.azucar).delete()
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.costo_receta, Decimal("500.00"))

    def test_nutricion_totales_y_por_porcion(self):
        datos = calcular_nutricion(self.producto)
        self.assertEqual(datos["totales"]["calorias"], Decimal("2550.00"))
        self.assertEqual(datos["totales"]["azucares"], Decimal("205.00"))
        self.assertEqual(datos["por_porcion"]["calorias"], Decimal("425.00"))
        self.assertEqual(datos["por_porcion"]["azucares"], Decimal("34.17"))
        self.assertEqual(datos["por_porcion"]["proteinas"], Decimal("8.33"))

    def test_reemplazar_receta_rechaza_ingrediente_inexistente(self):
        from apps.core.exceptions import DatosInvalidosError

        with self.assertRaises(DatosInvalidosError):
            reemplazar_receta(
                self.producto, [{"ingrediente_id": 99999, "cantidad": Decimal("1")}]
            )
        # La transacción atómica conserva la receta original.
        self.assertEqual(self.producto.receta_ingredientes.count(), 2)

    def test_reemplazar_receta_rechaza_duplicados(self):
        from apps.core.exceptions import DatosInvalidosError

        with self.assertRaises(DatosInvalidosError):
            reemplazar_receta(
                self.producto,
                [
                    {"ingrediente_id": self.harina.pk, "cantidad": Decimal("1")},
                    {"ingrediente_id": self.harina.pk, "cantidad": Decimal("2")},
                ],
            )


class ImagenProductoTests(TestCase):
    def setUp(self):
        self.producto = crear_producto(descripcion="Brownie con imagen")

    def test_producto_sin_imagen(self):
        self.assertTrue(self.producto.sin_imagen)
        self.assertIsNone(self.producto.imagen_principal)

    def test_imagen_por_archivo_local(self):
        imagen = ImagenProducto.objects.create(
            producto=self.producto,
            archivo=imagen_en_memoria(),
            es_principal=True,
            alt_text="Brownie recién horneado",
        )
        self.assertFalse(self.producto.sin_imagen)
        self.assertIn("productos/", imagen.url)
        self.assertEqual(imagen.alt_text, "Brownie recién horneado")

    def test_imagen_por_url_externa(self):
        imagen = ImagenProducto.objects.create(
            producto=self.producto,
            url_externa="https://ejemplo.com/postre.jpg",
            es_principal=True,
        )
        self.assertEqual(imagen.url, "https://ejemplo.com/postre.jpg")
        self.assertEqual(self.producto.imagen_principal.pk, imagen.pk)

    def test_formato_no_permitido(self):
        from django.core.exceptions import ValidationError

        imagen = ImagenProducto(
            producto=self.producto, archivo=imagen_en_memoria("GIF", "animado.gif")
        )
        with self.assertRaises(ValidationError):
            imagen.full_clean()

    def test_debe_haber_exactamente_una_fuente(self):
        from django.core.exceptions import ValidationError

        imagen = ImagenProducto(
            producto=self.producto,
            archivo=imagen_en_memoria(),
            url_externa="https://ejemplo.com/postre.jpg",
        )
        with self.assertRaises(ValidationError):
            imagen.full_clean()

    def test_solo_una_imagen_principal(self):
        primera = ImagenProducto.objects.create(
            producto=self.producto, archivo=imagen_en_memoria("PNG", "uno.png"), es_principal=True
        )
        segunda = ImagenProducto.objects.create(
            producto=self.producto, archivo=imagen_en_memoria("JPEG", "dos.jpg"), es_principal=True
        )
        primera.refresh_from_db()
        self.assertFalse(primera.es_principal)
        self.assertTrue(segunda.es_principal)


class CatalogoNuevosEndpointsTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.emprendedor = crear_usuario("emp@test.com", rol="emprendedor")
        self.api.force_authenticate(self.emprendedor)
        self.producto = crear_producto(descripcion="Cheesecake", precio="60000", stock=8)
        self.producto.porciones = 8
        self.producto.save(update_fields=["porciones"])
        self.ingrediente = Ingrediente.objects.create(
            nombre="Crema de leche", unidad="ml", precio_unitario=Decimal("0.01"),
            calorias=300, azucares=5, grasas=30, carbohidratos=4, proteinas=3,
        )
        reemplazar_receta(
            self.producto,
            [{"ingrediente_id": self.ingrediente.pk, "cantidad": Decimal("500")}],
        )

    def test_endpoint_costos(self):
        response = self.api.get(f"/api/v1/productos/{self.producto.pk}/costos/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["costo_receta"], "5.00")
        self.assertEqual(response.json()["costo_por_porcion"], "0.63")

    def test_endpoint_nutricion(self):
        response = self.api.get(f"/api/v1/productos/{self.producto.pk}/nutricion/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["totales"]["calorias"], "1500.00")
        self.assertEqual(response.json()["por_porcion"]["grasas"], "18.75")

    def test_endpoint_receta_put(self):
        response = self.api.put(
            f"/api/v1/productos/{self.producto.pk}/receta/",
            {
                "ingredientes": [
                    {"ingrediente": self.ingrediente.pk, "cantidad": "1000"},
                ]
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(len(response.json()), 1)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.costo_receta, Decimal("10.00"))

    def test_endpoint_agregar_imagen_y_serializacion(self):
        response = self.api.post(
            f"/api/v1/productos/{self.producto.pk}/imagenes/",
            {"archivo": imagen_en_memoria(), "es_principal": True},
            format="multipart",
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertTrue(response.json()["url"].startswith("/media/"))

        detalle = self.api.get(f"/api/v1/productos/{self.producto.pk}/")
        self.assertEqual(detalle.status_code, 200)
        self.assertTrue(detalle.json()["tiene_imagen"])
        self.assertEqual(len(detalle.json()["imagenes"]), 1)

    def test_endpoint_actualizar_precio_de_ingrediente(self):
        response = self.api.patch(
            f"/api/v1/ingredientes/{self.ingrediente.pk}/actualizar-precio/",
            {"precio_unitario": "0.02"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.costo_receta, Decimal("10.00"))

    def test_producto_sin_imagen_devuelve_null(self):
        detalle = self.api.get(f"/api/v1/productos/{self.producto.pk}/")
        self.assertEqual(detalle.status_code, 200)
        self.assertFalse(detalle.json()["tiene_imagen"])
        self.assertIsNone(detalle.json()["imagen_url"])


class RecetasInventarioWebTests(TestCase):
    """GUI web de recetas y materias primas."""

    @classmethod
    def setUpTestData(cls):
        cls.usuario = crear_usuario("chef@test.com", "Chef", "emprendedor")
        cls.producto = crear_producto(descripcion="Torta web", precio="50000", stock=10)
        cls.ingrediente = Ingrediente.objects.create(
            nombre="Harina web",
            unidad="kg",
            precio_unitario=Decimal("5000"),
            stock_actual=Decimal("1.5"),
            stock_minimo=Decimal("2"),
        )

    def setUp(self):
        self.client.force_login(self.usuario)

    def test_lista_recetas_muestra_producto_sin_receta(self):
        respuesta = self.client.get(reverse("catalogo:recetas"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Torta web")
        self.assertContains(respuesta, "Nueva receta")

    def test_editar_receta_crea_lineas_y_recalcula_costos(self):
        respuesta = self.client.post(
            reverse("catalogo:receta_edit", args=[self.producto.pk]),
            {
                "producto": self.producto.pk,
                "porciones": "5",
                "lineas-TOTAL_FORMS": "1",
                "lineas-INITIAL_FORMS": "0",
                "lineas-MIN_NUM_FORMS": "0",
                "lineas-MAX_NUM_FORMS": "1000",
                "lineas-0-ingrediente": self.ingrediente.pk,
                "lineas-0-cantidad": "0.5",
            },
        )
        self.assertEqual(respuesta.status_code, 302)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.porciones, 5)
        self.assertEqual(self.producto.receta_ingredientes.count(), 1)
        self.assertEqual(self.producto.costo_receta, Decimal("2500.00"))
        self.assertEqual(self.producto.costo_por_porcion, Decimal("500.00"))

    def test_lista_materias_primas_marca_stock_bajo(self):
        respuesta = self.client.get(reverse("catalogo:materias_primas"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Harina web")
        self.assertTrue(self.ingrediente.stock_bajo)
        self.assertEqual(self.ingrediente.estado_stock, "bajo")

    def test_crear_materia_prima_desde_la_gui(self):
        respuesta = self.client.post(
            reverse("catalogo:materia_prima_create"),
            {
                "nombre": "Azúcar web",
                "descripcion": "Refinada",
                "unidad": "kg",
                "precio_unitario": "4200",
                "stock_actual": "3",
                "stock_minimo": "1",
                "activo": "on",
                "calorias": "400",
                "azucares": "100",
                "grasas": "0",
                "carbohidratos": "100",
                "proteinas": "0",
            },
        )
        self.assertEqual(respuesta.status_code, 302)
        creado = Ingrediente.objects.get(nombre="Azúcar web")
        self.assertEqual(creado.costo_por_unidad_base, Decimal("4.2"))
