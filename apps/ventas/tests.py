"""Pruebas del registro de ventas, señales de stock/ingresos y API."""
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.core.exceptions import DatosInvalidosError, ProductoVencidoError, StockInsuficienteError
from apps.core.testing import crear_producto, crear_usuario
from apps.ventas.forms import ItemVentaFormSet
from apps.ventas.models import Ingreso, Venta
from apps.ventas.services import cambiar_estado, eliminar_venta, registrar_venta


class VentaServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.empleado = crear_usuario("david@test.com", "David", "empleado")
        cls.cliente = crear_usuario("maria@test.com", "María", "cliente")
        cls.producto = crear_producto("Torta de Chocolate", precio="10000", stock=10)
        cls.producto2 = crear_producto("Café con Leche", precio="5000", stock=20, tipo="bebida")

    def _crear_venta(self, items=None, **kwargs):
        datos = {
            "empleado_id": self.empleado.pk,
            "fecha": timezone.localdate(),
            "medio_pago": Venta.MEDIO_EFECTIVO,
            "items": [{"producto_id": self.producto.pk, "cantidad": 2}] if items is None else items,
        }
        datos.update(kwargs)
        return registrar_venta(**datos)

    def test_registrar_venta_descuenta_stock_y_genera_ingreso(self):
        venta = self._crear_venta()
        self.producto.refresh_from_db()
        self.assertEqual(venta.total, Decimal("20000.00"))
        self.assertEqual(self.producto.stock, 8)
        self.assertEqual(Ingreso.objects.filter(detalle_venta__venta=venta).count(), 1)
        self.assertEqual(venta.detalles.count(), 1)

    def test_venta_multi_producto_suma_totales(self):
        venta = self._crear_venta(
            items=[
                {"producto_id": self.producto.pk, "cantidad": 1},
                {"producto_id": self.producto2.pk, "cantidad": 3},
            ]
        )
        self.assertEqual(venta.total, Decimal("25000.00"))
        self.assertEqual(venta.cantidad_items, 4)
        self.assertEqual(Ingreso.objects.filter(detalle_venta__venta=venta).count(), 2)

    def test_carrito_acepta_mas_de_cuatro_productos(self):
        extras = [
            crear_producto(f"Producto extra {i}", precio="1000", stock=5) for i in range(3)
        ]
        items = [
            {"producto_id": self.producto.pk, "cantidad": 1},
            {"producto_id": self.producto2.pk, "cantidad": 1},
        ] + [{"producto_id": p.pk, "cantidad": 1} for p in extras]
        venta = self._crear_venta(items=items)
        self.assertEqual(venta.detalles.count(), 5)
        self.assertEqual(venta.total, Decimal("18000.00"))

    def test_formset_no_tiene_tope_de_productos(self):
        self.assertGreater(ItemVentaFormSet.max_num, 4)
        self.assertEqual(ItemVentaFormSet.max_num, ItemVentaFormSet.absolute_max)

    def test_cliente_nombre_manual_es_obligatorio(self):
        with self.assertRaises(DatosInvalidosError):
            self._crear_venta(cliente_nombre="   ")
        self.assertEqual(Venta.objects.count(), 0)

    def test_carrito_vacio_es_rechazado(self):
        with self.assertRaises(DatosInvalidosError):
            self._crear_venta(items=[])

    def test_stock_insuficiente_no_crea_venta(self):
        with self.assertRaises(StockInsuficienteError):
            self._crear_venta(items=[{"producto_id": self.producto.pk, "cantidad": 99}])
        self.assertEqual(Venta.objects.count(), 0)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 10)

    def test_producto_vencido_no_se_vende(self):
        vencido = crear_producto("Postre viejo", stock=10, dias_caducidad=-1)
        with self.assertRaises(ProductoVencidoError):
            self._crear_venta(items=[{"producto_id": vencido.pk, "cantidad": 1}])
        self.assertEqual(Venta.objects.count(), 0)

    def test_fecha_futura_es_rechazada(self):
        from datetime import timedelta

        with self.assertRaises(DatosInvalidosError):
            self._crear_venta(fecha=timezone.localdate() + timedelta(days=1))

    def test_cancelar_restaura_stock_y_elimina_ingresos(self):
        venta = self._crear_venta()
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 8)

        cambiar_estado(venta, Venta.ESTADO_CANCELADO)
        venta.refresh_from_db()
        self.producto.refresh_from_db()
        self.assertEqual(venta.estado, Venta.ESTADO_CANCELADO)
        self.assertTrue(venta.stock_restaurado)
        self.assertEqual(self.producto.stock, 10)
        self.assertEqual(Ingreso.objects.filter(detalle_venta__venta=venta).count(), 0)

    def test_transicion_de_estado_invalida(self):
        venta = self._crear_venta(estado=Venta.ESTADO_ENTREGADO)
        with self.assertRaises(DatosInvalidosError):
            cambiar_estado(venta, Venta.ESTADO_PAGADO)

    def test_eliminar_venta_restaura_stock(self):
        venta = self._crear_venta()
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 8)
        eliminar_venta(venta)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 10)
        self.assertFalse(Venta.objects.filter(pk=venta.pk).exists())


class VentaWebTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.empleado = crear_usuario("web@test.com", "Empleado Web", "empleado")
        cls.productos = [
            crear_producto(f"Producto web {i}", precio="1000", stock=10) for i in range(5)
        ]

    def setUp(self):
        self.client.force_login(self.empleado)

    def _payload(self, total=5):
        datos = {
            "fecha": timezone.localdate().isoformat(),
            "empleado": self.empleado.empleado.pk,
            "cliente_nombre": "Cliente Web",
            "medio_pago": Venta.MEDIO_EFECTIVO,
            "estado": Venta.ESTADO_PAGADO,
            "items-TOTAL_FORMS": str(total),
            "items-INITIAL_FORMS": "0",
            "items-MIN_NUM_FORMS": "1",
            "items-MAX_NUM_FORMS": "10000",
        }
        for indice in range(total):
            datos[f"items-{indice}-producto"] = self.productos[indice].pk
            datos[f"items-{indice}-cantidad"] = 1
        return datos

    def test_pagina_de_venta_muestra_carrito_y_cliente_manual(self):
        respuesta = self.client.get(reverse("ventas:create"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "data-carrito-body")
        self.assertContains(respuesta, "cliente_nombre")

    def test_registra_carrito_web_con_cinco_productos(self):
        respuesta = self.client.post(reverse("ventas:create"), self._payload())
        self.assertEqual(respuesta.status_code, 302, respuesta.content)
        venta = Venta.objects.get()
        self.assertEqual(venta.nombre_cliente, "Cliente Web")
        self.assertEqual(venta.detalles.count(), 5)
        self.assertEqual(venta.total, Decimal("5000.00"))


class VentaApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.empleado = crear_usuario("david@test.com", "David", "empleado")
        cls.cliente = crear_usuario("maria@test.com", "María", "cliente")
        cls.producto = crear_producto("Torta de Chocolate", precio="12000", stock=15)

    def setUp(self):
        self.api = APIClient()

    def _payload(self):
        return {
            "empleado": self.empleado.pk,
            "cliente_nombre": "María López",
            "medio_pago": Venta.MEDIO_EFECTIVO,
            "estado": Venta.ESTADO_PAGADO,
            "items": [{"producto_id": self.producto.pk, "cantidad": 2}],
        }

    def test_empleado_registra_venta_por_api(self):
        self.api.force_authenticate(self.empleado)
        response = self.api.post("/api/v1/ventas/", self._payload(), format="json")
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["total"], "24000.00")
        self.assertEqual(response.json()["cliente_nombre"], "María López")
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 13)

    def test_api_rechaza_cliente_nombre_vacio(self):
        self.api.force_authenticate(self.empleado)
        payload = self._payload()
        payload["cliente_nombre"] = "   "
        response = self.api.post("/api/v1/ventas/", payload, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("cliente_nombre", response.json()["detalles"])
        self.assertEqual(Venta.objects.count(), 0)

    def test_cliente_no_puede_registrar_venta(self):
        self.api.force_authenticate(self.cliente)
        response = self.api.post("/api/v1/ventas/", self._payload(), format="json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Venta.objects.count(), 0)

    def test_resumen_de_ventas(self):
        self.api.force_authenticate(self.empleado)
        self.api.post("/api/v1/ventas/", self._payload(), format="json")
        response = self.api.get("/api/v1/ventas/resumen/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["numero_ventas"], 1)
        self.assertEqual(Decimal(response.json()["total"]), Decimal("24000.00"))

    def test_cambiar_estado_por_api(self):
        self.api.force_authenticate(self.empleado)
        creada = self.api.post("/api/v1/ventas/", self._payload(), format="json")
        venta_id = creada.json()["id_venta"]
        response = self.api.post(
            f"/api/v1/ventas/{venta_id}/cambiar-estado/",
            {"estado": Venta.ESTADO_ENTREGADO},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["estado"], Venta.ESTADO_ENTREGADO)
