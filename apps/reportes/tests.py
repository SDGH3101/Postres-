"""Pruebas de reportes: filtros multicriterio, KPIs, estadísticas y exportaciones."""
from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.core.testing import crear_categoria, crear_producto, crear_usuario
from apps.finanzas.models import Gasto
from apps.reportes.forms import FiltrosReporteForm, filtros_desde_get
from apps.reportes.services import (
    FiltrosVenta,
    calcular_kpis,
    estadisticas_generales,
    exportar_ventas_csv,
    exportar_ventas_excel,
    productos_mas_vendidos,
    ventas_filtradas,
    ventas_por_categoria,
)
from apps.ventas.models import Venta
from apps.ventas.services import registrar_venta


class ReportesBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.hoy = timezone.localdate()
        cls.empleado = crear_usuario("david@test.com", "David", "empleado")
        cls.emprendedor = crear_usuario("laura@test.com", "Laura", "emprendedor")
        cls.cat_postres = crear_categoria("Postres")
        cls.cat_bebidas = crear_categoria("Bebidas")
        cls.torta = crear_producto("Torta de Chocolate", precio="20000", stock=100, categoria=cls.cat_postres)
        cls.cafe = crear_producto("Café con Leche", precio="5000", stock=100, categoria=cls.cat_bebidas, tipo="bebida")

        cls.venta_pagada = registrar_venta(
            empleado_id=cls.empleado.pk,
            fecha=cls.hoy,
            medio_pago=Venta.MEDIO_EFECTIVO,
            estado=Venta.ESTADO_PAGADO,
            items=[{"producto_id": cls.torta.pk, "cantidad": 1}],
        )
        cls.venta_pendiente = registrar_venta(
            empleado_id=cls.empleado.pk,
            fecha=cls.hoy - timedelta(days=5),
            medio_pago=Venta.MEDIO_NEQUI,
            estado=Venta.ESTADO_PENDIENTE,
            items=[{"producto_id": cls.cafe.pk, "cantidad": 3}],
        )
        Gasto.objects.create(
            descripcion="Insumos",
            categoria="Insumos",
            fecha=cls.hoy,
            monto=Decimal("5000"),
            emprendedor=cls.emprendedor.emprendedor,
        )


class FiltrosReportesTests(ReportesBase):
    def test_filtro_por_estado(self):
        filtros = FiltrosVenta(estado=Venta.ESTADO_PAGADO)
        self.assertEqual(list(ventas_filtradas(filtros)), [self.venta_pagada])

    def test_filtro_por_rango_de_fechas(self):
        filtros = FiltrosVenta(
            fecha_inicio=self.hoy - timedelta(days=6),
            fecha_fin=self.hoy - timedelta(days=4),
        )
        self.assertEqual(list(ventas_filtradas(filtros)), [self.venta_pendiente])

    def test_filtro_por_categoria_y_producto(self):
        filtros_categoria = FiltrosVenta(categoria=self.cat_bebidas.pk)
        self.assertEqual(list(ventas_filtradas(filtros_categoria)), [self.venta_pendiente])

        filtros_producto = FiltrosVenta(producto=self.torta.pk)
        self.assertEqual(list(ventas_filtradas(filtros_producto)), [self.venta_pagada])

    def test_filtros_combinados(self):
        filtros = FiltrosVenta(estado=Venta.ESTADO_PAGADO, categoria=self.cat_bebidas.pk)
        self.assertEqual(ventas_filtradas(filtros).count(), 0)

    def test_formulario_rechaza_rango_invertido(self):
        form = FiltrosReporteForm(
            {"fecha_inicio": self.hoy.isoformat(), "fecha_fin": (self.hoy - timedelta(days=3)).isoformat()}
        )
        self.assertFalse(form.is_valid())
        self.assertIn("__all__", form.errors)

    def test_filtros_desde_get_normaliza_periodo_invalido(self):
        filtros, _, periodo = filtros_desde_get({"periodo": "trimestral"})
        self.assertEqual(periodo, "mensual")
        self.assertIsInstance(filtros, FiltrosVenta)


class EstadisticasReportesTests(ReportesBase):
    def test_kpis_calculan_ingresos_gastos_utilidad_y_ticket(self):
        kpis = calcular_kpis()
        self.assertEqual(kpis["ingresos"], Decimal("35000.00"))
        self.assertEqual(kpis["gastos"], Decimal("5000.00"))
        self.assertEqual(kpis["utilidad"], Decimal("30000.00"))
        self.assertEqual(kpis["numero_ventas"], 2)
        self.assertEqual(kpis["ticket"], Decimal("17500.00"))

    def test_kpis_respetan_filtros(self):
        kpis = calcular_kpis(FiltrosVenta(estado=Venta.ESTADO_PAGADO))
        self.assertEqual(kpis["ingresos"], Decimal("20000.00"))
        self.assertEqual(kpis["numero_ventas"], 1)

    def test_producto_mas_vendido_por_unidades(self):
        top = productos_mas_vendidos(limite=5)
        self.assertEqual(top[0]["producto__descripcion"], "Café con Leche")
        self.assertEqual(top[0]["cantidad_vendida"], 3)

    def test_ventas_por_categoria(self):
        filas = {f["categoria"]: f for f in ventas_por_categoria()}
        self.assertEqual(filas["Bebidas"]["cantidad"], 3)
        self.assertEqual(filas["Postres"]["ingresos"], Decimal("20000.00"))

    def test_estadisticas_generales_incluye_ranking_y_conteos(self):
        datos = estadisticas_generales()
        self.assertEqual(datos["conteos"]["productos"], 2)
        self.assertEqual(datos["postre_mas_popular"]["producto__descripcion"], "Café con Leche")
        self.assertEqual(len(datos["ventas_por_estado"]), 2)
        self.assertIn("saldo_caja", datos)

    def test_exportacion_csv(self):
        contenido = exportar_ventas_csv()
        self.assertTrue(contenido.startswith(b"\xef\xbb\xbf"))
        texto = contenido.decode("utf-8-sig")
        self.assertIn("ID;Fecha;Cliente;Empleado", texto)
        self.assertIn("Café con Leche", texto)

    def test_exportacion_excel(self):
        contenido = exportar_ventas_excel()
        self.assertTrue(contenido.startswith(b"PK"))


class ReportesApiYWebTests(ReportesBase):
    def setUp(self):
        self.api = APIClient()

    def test_api_kpis_requiere_emprendedor(self):
        self.api.force_authenticate(self.empleado)
        self.assertEqual(self.api.get("/api/v1/reportes/kpis/").status_code, 403)

        self.api.force_authenticate(self.emprendedor)
        response = self.api.get("/api/v1/reportes/kpis/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Decimal(response.json()["kpis"]["ingresos"]), Decimal("35000.00"))

    def test_api_estadisticas_y_top_productos(self):
        self.api.force_authenticate(self.emprendedor)
        response = self.api.get("/api/v1/reportes/estadisticas/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["conteos"]["productos"], 2)

        top = self.api.get("/api/v1/reportes/productos-mas-vendidos/?limite=1")
        self.assertEqual(top.status_code, 200)
        self.assertEqual(len(top.json()), 1)

    def test_api_exportar_csv(self):
        self.api.force_authenticate(self.emprendedor)
        response = self.api.get("/api/v1/reportes/exportar/csv/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])

    def test_vista_web_reportes_con_filtros(self):
        self.client.force_login(self.emprendedor)
        response = self.client.get(reverse("reportes:index"), {"estado": Venta.ESTADO_PAGADO})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Tablero Estratégico")
        self.assertEqual(len(response.context["ventas"]), 1)

    def test_vista_imprimible(self):
        self.client.force_login(self.emprendedor)
        response = self.client.get(reverse("reportes:imprimir"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Reporte de ventas")
