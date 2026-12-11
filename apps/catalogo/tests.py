"""Pruebas del catálogo, inventario, carga masiva y API."""
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from apps.catalogo.forms import ProductoForm, importar_productos_csv
from apps.catalogo.models import Categoria, Producto
from apps.core.testing import crear_categoria, crear_producto, crear_usuario


class InventarioTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.categoria = crear_categoria("Chocolates")

    def test_estado_inventario_vencido_tiene_prioridad(self):
        producto = crear_producto(stock=0, dias_caducidad=-1)
        self.assertEqual(producto.estado_inventario, "vencido")

    def test_estado_inventario_por_vencer(self):
        producto = crear_producto(stock=10, dias_caducidad=2)
        self.assertEqual(producto.estado_inventario, "por_vencer")

    def test_estado_inventario_agotado_y_bajo(self):
        agotado = crear_producto(stock=0, dias_caducidad=20)
        bajo = crear_producto(stock=5, stock_minimo=5, dias_caducidad=20)
        self.assertEqual(agotado.estado_inventario, "agotado")
        self.assertEqual(bajo.estado_inventario, "bajo")

    def test_disponibles_excluye_agotados_y_vencidos(self):
        crear_producto("Disponible", stock=10, dias_caducidad=5)
        crear_producto("Agotado", stock=0, dias_caducidad=5)
        crear_producto("Vencido", stock=10, dias_caducidad=-1)
        descripciones = list(Producto.disponibles().values_list("descripcion", flat=True))
        self.assertIn("Disponible", descripciones)
        self.assertNotIn("Agotado", descripciones)
        self.assertNotIn("Vencido", descripciones)

    def test_stock_bajo_usa_stock_minimo(self):
        crear_producto("Bajo", stock=3, stock_minimo=5)
        crear_producto("Suficiente", stock=30, stock_minimo=5)
        self.assertEqual(list(Producto.stock_bajo().values_list("descripcion", flat=True)), ["Bajo"])


class ImportacionCsvTests(TestCase):
    def _csv(self, texto: str) -> SimpleUploadedFile:
        return SimpleUploadedFile("productos.csv", texto.encode("utf-8"), content_type="text/csv")

    def test_importa_productos_nuevos_y_categorias(self):
        archivo = self._csv(
            "descripcion,tipo,categoria,precio,stock,stock_minimo,fecha_caducidad\n"
            "Torta de Zanahoria,postre,Harinas,25000,15,3,2026-12-31\n"
            "Jugo de Naranja,bebida,Frutas,7000,40,10,\n"
        )
        resultado = importar_productos_csv(archivo)
        self.assertEqual(resultado["creados"], 2)
        self.assertEqual(resultado["errores"], [])
        self.assertTrue(Producto.objects.filter(descripcion="Torta de Zanahoria").exists())
        self.assertTrue(Categoria.objects.filter(nombre_categoria="Harinas").exists())
        jugo = Producto.objects.get(descripcion="Jugo de Naranja")
        self.assertEqual(jugo.tipo, Producto.TIPO_BEBIDA)
        self.assertIsNone(jugo.fecha_caducidad)

    def test_importacion_actualiza_producto_existente(self):
        crear_producto("Torta de Zanahoria", precio="20000", stock=5)
        archivo = self._csv(
            "descripcion,precio,stock\n"
            "Torta de Zanahoria,26000,18\n"
        )
        resultado = importar_productos_csv(archivo)
        self.assertEqual(resultado["actualizados"], 1)
        producto = Producto.objects.get(descripcion="Torta de Zanahoria")
        self.assertEqual(producto.precio, Decimal("26000"))
        self.assertEqual(producto.stock, 18)

    def test_importacion_reporta_filas_invalidas_sin_abortar(self):
        archivo = self._csv(
            "descripcion,precio,stock\n"
            "AB,1000,5\n"
            "Producto Válido,9000,7\n"
            "Otro Inválido,no-es-precio,7\n"
        )
        resultado = importar_productos_csv(archivo)
        self.assertEqual(resultado["total"], 3)
        self.assertEqual(resultado["creados"], 1)
        self.assertEqual(len(resultado["errores"]), 2)
        self.assertEqual(resultado["validas"], 1)
        self.assertEqual(
            [fila["estado"] for fila in resultado["filas"]],
            ["error", "creado", "error"],
        )
        self.assertTrue(Producto.objects.filter(descripcion="Producto Válido").exists())

    def test_csv_sin_columnas_requeridas_lanza_error(self):
        from django.core.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            importar_productos_csv(self._csv("nombre,valor\nTorta,1000\n"))


class ImagenYPlantillaTests(TestCase):
    @staticmethod
    def _png(nombre: str) -> SimpleUploadedFile:
        buffer = BytesIO()
        Image.new("RGB", (2, 2), color="pink").save(buffer, format="PNG")
        return SimpleUploadedFile(nombre, buffer.getvalue(), content_type="image/png")

    @staticmethod
    def _datos(descripcion: str) -> dict:
        return {
            "descripcion": descripcion,
            "tipo": "postre",
            "categoria": "",
            "precio": "12000",
            "stock": "8",
            "stock_minimo": "2",
            "fecha_caducidad": "",
        }

    def test_formulario_guarda_y_reemplaza_imagen_principal(self):
        with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            form = ProductoForm(self._datos("Torta con foto"), {"imagen": self._png("torta.png")})
            self.assertTrue(form.is_valid(), form.errors)
            producto = form.save()
            primera = producto.imagen_principal
            self.assertIsNotNone(primera)
            self.assertEqual(producto.imagenes.filter(es_principal=True).count(), 1)

            edicion = ProductoForm(
                self._datos("Torta con foto"),
                {"imagen": self._png("torta-nueva.png")},
                instance=producto,
            )
            self.assertTrue(edicion.is_valid(), edicion.errors)
            edicion.save()
            producto.refresh_from_db()
            self.assertEqual(producto.imagenes.count(), 1)
            self.assertNotEqual(producto.imagen_principal.archivo.name, primera.archivo.name)

    def test_formulario_rechaza_archivo_que_no_es_imagen(self):
        archivo = SimpleUploadedFile("no-imagen.png", b"texto", content_type="image/png")
        form = ProductoForm(self._datos("Postre inválido"), {"imagen": archivo})
        self.assertFalse(form.is_valid())
        self.assertIn("imagen", form.errors)

    def test_pagina_importar_muestra_zona_de_arrastre_y_plantilla(self):
        usuario = crear_usuario("empleado@test.com", "Empleado", "empleado")
        self.client.force_login(usuario)
        respuesta = self.client.get(reverse("catalogo:producto_importar"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "data-dropzone")
        self.assertContains(respuesta, "Descargar plantilla CSV")

    def test_pagina_crear_producto_muestra_vista_previa_de_imagen(self):
        usuario = crear_usuario("empleado@test.com", "Empleado", "empleado")
        self.client.force_login(usuario)
        respuesta = self.client.get(reverse("catalogo:producto_create"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "data-imagen-preview")
        self.assertContains(respuesta, "multipart/form-data")

    def test_plantilla_csv_incluye_columnas_esperadas(self):
        usuario = crear_usuario("empleado@test.com", "Empleado", "empleado")
        self.client.force_login(usuario)
        respuesta = self.client.get(reverse("catalogo:producto_importar_plantilla"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("attachment", respuesta["Content-Disposition"])
        contenido = respuesta.content.decode("utf-8-sig")
        self.assertIn("descripcion,precio,stock,tipo,categoria,stock_minimo,fecha_caducidad,porciones", contenido)
        self.assertIn("Cheesecake de Maracuyá", contenido)
        self.assertIn("Caja de Regalo Especial", contenido)

        archivo = SimpleUploadedFile("plantilla.csv", respuesta.content, content_type="text/csv")
        resultado = importar_productos_csv(archivo)
        self.assertEqual(resultado["total"], 6)
        self.assertEqual(resultado["errores"], [])
        self.assertEqual(resultado["creados"], 6)

    def test_importacion_acepta_bytes_directos(self):
        contenido = "descripcion,precio,stock\nTorta de Coco,9000,4\n".encode("utf-8")
        resultado = importar_productos_csv(contenido)
        self.assertEqual(resultado["creados"], 1)
        self.assertEqual(resultado["errores"], [])


class CatalogoApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.emprendedor = crear_usuario("laura@test.com", "Laura", "emprendedor")
        cls.cliente = crear_usuario("maria@test.com", "María", "cliente")
        cls.categoria = crear_categoria("Postres")
        cls.producto = crear_producto("Torta de Chocolate", categoria=cls.categoria)

    def setUp(self):
        self.api = APIClient()

    def test_api_requiere_autenticacion(self):
        response = self.api.get("/api/v1/productos/")
        self.assertIn(response.status_code, (401, 403))

    def test_cliente_puede_leer_catalogo(self):
        self.api.force_authenticate(self.cliente)
        response = self.api.get("/api/v1/productos/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)

    def test_cliente_no_puede_crear_productos(self):
        self.api.force_authenticate(self.cliente)
        response = self.api.post(
            "/api/v1/productos/",
            {"descripcion": "Nuevo", "precio": "1000", "stock": 5, "tipo": "postre"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_emprendedor_crea_producto(self):
        self.api.force_authenticate(self.emprendedor)
        response = self.api.post(
            "/api/v1/productos/",
            {
                "descripcion": "Mousse de Chocolate",
                "precio": "18000",
                "stock": 12,
                "stock_minimo": 3,
                "tipo": "postre",
                "categoria": self.categoria.pk,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(Producto.objects.filter(descripcion="Mousse de Chocolate").exists())

    def test_filtro_por_categoria_y_estado(self):
        crear_producto("Agotado", stock=0, categoria=self.categoria)
        self.api.force_authenticate(self.cliente)
        response = self.api.get(f"/api/v1/productos/?categoria={self.categoria.pk}&estado=agotado")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)
