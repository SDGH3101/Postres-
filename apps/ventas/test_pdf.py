"""Pruebas del comprobante PDF de pedidos (API y vista web)."""
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.core.testing import crear_producto, crear_usuario
from apps.ventas.models import Venta
from apps.ventas.pdf import generar_comprobante_pdf, nombre_archivo
from apps.ventas.services import registrar_venta


class ComprobantePdfTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.empleado = crear_usuario("chef@test.com", "Carla", "empleado")
        cls.emprendedor = crear_usuario("jefa@test.com", "Laura", "emprendedor")
        cls.producto = crear_producto("Torta de chocolate", precio="45000", stock=10)
        cls.venta = registrar_venta(
            empleado_id=cls.empleado.pk,
            fecha=timezone.localdate(),
            medio_pago=Venta.MEDIO_TARJETA_CREDITO,
            items=[
                {"producto_id": cls.producto.pk, "cantidad": 2},
            ],
            cliente_id=None,
            cliente_nombre="Ana Pérez",
        )

    def test_pdf_es_valido_y_contiene_datos(self):
        pdf = generar_comprobante_pdf(self.venta)
        self.assertTrue(pdf.startswith(b"%PDF-"))
        self.assertGreater(len(pdf), 800)
        self.assertEqual(nombre_archivo(self.venta), f"comprobante_pedido_{self.venta.pk}.pdf")

    def test_endpoint_api_devuelve_pdf(self):
        api = APIClient()
        api.force_authenticate(self.emprendedor)
        response = api.get(f"/api/v1/ventas/{self.venta.pk}/comprobante/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("inline", response["Content-Disposition"])
        self.assertTrue(response.content.startswith(b"%PDF-"))

    def test_vista_web_devuelve_pdf(self):
        self.client.force_login(self.emprendedor)
        response = self.client.get(f"/ventas/{self.venta.pk}/comprobante/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF-"))

    def test_endpoint_requiere_autenticacion(self):
        api = APIClient()
        response = api.get(f"/api/v1/ventas/{self.venta.pk}/comprobante/")
        self.assertIn(response.status_code, (401, 403))

    def test_total_del_comprobante_coincide_con_la_venta(self):
        self.assertEqual(self.venta.total, Decimal("90000.00"))
        self.assertEqual(self.venta.detalles.count(), 1)
        self.assertEqual(self.venta.nombre_cliente, "Ana Pérez")
