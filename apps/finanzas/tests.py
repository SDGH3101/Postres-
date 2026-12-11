"""Pruebas de gastos, presupuestos y API de finanzas."""
from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.core.testing import crear_usuario
from apps.finanzas.forms import CompraMenorForm, GastoForm
from apps.finanzas.models import ComprasMenores, Gasto, Presupuesto
from apps.finanzas.services import (
    emprendedor_para,
    presupuestos_con_avance,
    registrar_compra_menor,
    registrar_ingreso,
    resumen_presupuesto,
    saldo_caja,
    total_gastos,
)
from apps.ventas.models import Ingreso


class FinanzasServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.emprendedor_usuario = crear_usuario("laura@test.com", "Laura", "emprendedor")
        cls.emprendedor = cls.emprendedor_usuario.emprendedor

    def test_total_gastos_suma_gastos_y_compras(self):
        Gasto.objects.create(descripcion="Insumos", monto=Decimal("100000"), emprendedor=self.emprendedor)
        ComprasMenores.objects.create(descripcion="Fresas", monto=Decimal("25000"), emprendedor=self.emprendedor)
        totales = total_gastos()
        self.assertEqual(totales["gastos"], Decimal("100000"))
        self.assertEqual(totales["compras"], Decimal("25000"))
        self.assertEqual(totales["total"], Decimal("125000"))

    def test_rango_actual_mensual(self):
        presupuesto = Presupuesto.objects.create(
            emprendedor=self.emprendedor,
            tipo=Presupuesto.TIPO_MENSUAL,
            monto=Decimal("1000000"),
            fecha_inicio=date(2026, 1, 1),
        )
        inicio, fin = presupuesto.rango_actual(hoy=date(2026, 11, 11))
        self.assertEqual(inicio, date(2026, 11, 1))
        self.assertEqual(fin, date(2026, 11, 30))

    def test_rango_actual_anual(self):
        presupuesto = Presupuesto.objects.create(
            emprendedor=self.emprendedor,
            tipo=Presupuesto.TIPO_ANUAL,
            monto=Decimal("12000000"),
            fecha_inicio=date(2024, 1, 1),
        )
        inicio, fin = presupuesto.rango_actual(hoy=date(2026, 6, 15))
        self.assertEqual(inicio, date(2026, 1, 1))
        self.assertEqual(fin, date(2026, 12, 31))

    def test_gasto_real_y_porcentaje_usado(self):
        presupuesto = Presupuesto.objects.create(
            emprendedor=self.emprendedor,
            tipo=Presupuesto.TIPO_MENSUAL,
            monto=Decimal("100000"),
            fecha_inicio=date(2026, 11, 1),
        )
        Gasto.objects.create(
            descripcion="Insumos",
            fecha=date(2026, 11, 5),
            monto=Decimal("30000"),
            emprendedor=self.emprendedor,
        )
        ComprasMenores.objects.create(
            descripcion="Fresas",
            fecha=date(2026, 11, 6),
            monto=Decimal("20000"),
            emprendedor=self.emprendedor,
        )
        self.assertEqual(presupuesto.gasto_real(hoy=date(2026, 11, 11)), Decimal("50000"))
        self.assertEqual(presupuesto.porcentaje_usado(hoy=date(2026, 11, 11)), Decimal("50.0"))

    def test_emprendedor_para_usa_el_perfil_del_usuario(self):
        self.assertEqual(emprendedor_para(self.emprendedor_usuario), self.emprendedor)

    def test_presupuestos_con_avance(self):
        Presupuesto.objects.create(
            emprendedor=self.emprendedor,
            tipo=Presupuesto.TIPO_MENSUAL,
            monto=Decimal("500000"),
            fecha_inicio=date(2026, 11, 1),
        )
        filas = presupuestos_con_avance(self.emprendedor)
        self.assertEqual(len(filas), 1)
        self.assertIn("porcentaje", filas[0])
        self.assertIn("gasto_real", filas[0])


class FechasGastoTests(TestCase):
    def test_formularios_rechazan_fecha_pasada_y_muestran_minimo(self):
        ayer = timezone.localdate() - timedelta(days=1)
        gasto = GastoForm({
            "descripcion": "Insumos atrasados",
            "categoria": "Insumos y materia prima de repostería",
            "fecha": ayer.isoformat(),
            "monto": "10000",
        })
        self.assertFalse(gasto.is_valid())
        self.assertIn("fecha", gasto.errors)
        self.assertEqual(gasto.fields["fecha"].widget.attrs["min"], timezone.localdate().isoformat())

        compra = CompraMenorForm({
            "descripcion": "Fresas atrasadas",
            "fecha": ayer.isoformat(),
            "monto": "5000",
            "categoria": "",
        })
        self.assertFalse(compra.is_valid())
        self.assertIn("fecha", compra.errors)

    def test_formulario_gasto_acepta_fecha_de_hoy(self):
        emprendedor = crear_usuario("jefa@test.com", "Jefa", "emprendedor").emprendedor
        presupuesto = Presupuesto.objects.create(
            emprendedor=emprendedor,
            tipo=Presupuesto.TIPO_MENSUAL,
            monto=Decimal("500000"),
            fecha_inicio=timezone.localdate(),
        )
        form = GastoForm({
            "descripcion": "Insumos de hoy",
            "categoria": "Insumos y materia prima de repostería",
            "fecha": timezone.localdate().isoformat(),
            "monto": "10000",
        })
        self.assertTrue(form.is_valid(), form.errors)
        self.assertNotIn("presupuesto", form.fields)


class FinanzasApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.emprendedor = crear_usuario("laura@test.com", "Laura", "emprendedor")
        cls.empleado = crear_usuario("david@test.com", "David", "empleado")
        cls.cliente = crear_usuario("maria@test.com", "María", "cliente")

    def setUp(self):
        self.api = APIClient()

    def test_empleado_registra_gasto(self):
        self.api.force_authenticate(self.empleado)
        response = self.api.post(
            "/api/v1/gastos/",
            {
                "descripcion": "Compra de harina",
                "categoria": "Insumos y materia prima de repostería",
                "monto": "45000",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        gasto = Gasto.objects.get()
        self.assertEqual(gasto.emprendedor.usuario.correo, "laura@test.com")

    def test_api_rechaza_gasto_con_fecha_pasada(self):
        self.api.force_authenticate(self.empleado)
        ayer = timezone.localdate() - timedelta(days=1)
        response = self.api.post(
            "/api/v1/gastos/",
            {
                "descripcion": "Compra de harina",
                "categoria": "Insumos y materia prima de repostería",
                "monto": "45000",
                "fecha": ayer.isoformat(),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("fecha", response.json()["detalles"])
        self.assertEqual(Gasto.objects.count(), 0)

    def test_cliente_no_puede_registrar_gasto(self):
        self.api.force_authenticate(self.cliente)
        response = self.api.post(
            "/api/v1/gastos/",
            {
                "descripcion": "Compra de harina",
                "categoria": "Insumos y materia prima de repostería",
                "monto": "45000",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_solo_emprendedor_ve_presupuestos(self):
        self.api.force_authenticate(self.empleado)
        self.assertEqual(self.api.get("/api/v1/presupuestos/").status_code, 403)

        self.api.force_authenticate(self.emprendedor)
        self.assertEqual(self.api.get("/api/v1/presupuestos/").status_code, 200)

    def test_resumen_de_presupuestos(self):
        Presupuesto.objects.create(
            emprendedor=self.emprendedor.emprendedor,
            tipo=Presupuesto.TIPO_MENSUAL,
            monto=Decimal("800000"),
            fecha_inicio=date(2026, 11, 1),
        )
        self.api.force_authenticate(self.emprendedor)
        response = self.api.get("/api/v1/presupuestos/resumen/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["presupuestos"]), 1)


class PresupuestoYCajaTests(TestCase):
    """Cada gasto/compra descuenta el presupuesto y la caja; el ingreso suma caja."""

    @classmethod
    def setUpTestData(cls):
        cls.usuario = crear_usuario("caja@test.com", "Caja", "emprendedor")
        cls.emprendedor = cls.usuario.emprendedor

    def _presupuesto(self, monto="50000"):
        return Presupuesto.objects.create(
            emprendedor=self.emprendedor,
            tipo=Presupuesto.TIPO_MENSUAL,
            monto=Decimal(monto),
            fecha_inicio=timezone.localdate(),
        )

    def test_compra_menor_descuenta_presupuesto_y_caja(self):
        Ingreso.objects.create(
            fecha=timezone.localdate(), monto=Decimal("100000"), concepto="Abono pedido"
        )
        self._presupuesto("50000")
        registrar_compra_menor(
            emprendedor=self.emprendedor,
            descripcion="Domicilio",
            categoria_gasto="Transporte, domicilios y logística",
            fecha=timezone.localdate(),
            monto=Decimal("20000"),
        )
        fila = resumen_presupuesto(self.emprendedor)[0]
        self.assertEqual(fila["gasto_real"], Decimal("20000"))
        self.assertEqual(fila["saldo_disponible"], Decimal("30000"))
        self.assertFalse(fila["excedido"])
        self.assertEqual(saldo_caja()["saldo_caja"], Decimal("80000.00"))

    def test_ingreso_aumenta_saldo_de_caja(self):
        registrar_ingreso(
            fecha=timezone.localdate(),
            monto=Decimal("150000"),
            concepto="Pedido especial",
        )
        saldo = saldo_caja()
        self.assertEqual(saldo["total_ingresos"], Decimal("150000.00"))
        self.assertEqual(saldo["saldo_caja"], Decimal("150000.00"))

    def test_presupuesto_excedido_se_marca(self):
        self._presupuesto("10000")
        registrar_compra_menor(
            emprendedor=self.emprendedor,
            descripcion="Insumos urgentes",
            categoria_gasto="Insumos y materia prima de repostería",
            fecha=timezone.localdate(),
            monto=Decimal("15000"),
        )
        fila = resumen_presupuesto(self.emprendedor)[0]
        self.assertTrue(fila["excedido"])
        self.assertEqual(fila["saldo_disponible"], Decimal("-5000"))
        self.assertEqual(fila["disponible"], Decimal("0"))
