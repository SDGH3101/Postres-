"""Pruebas del panel principal, salud, errores y protección CSRF."""
from django.test import Client, TestCase
from django.urls import reverse

from apps.core.testing import crear_producto, crear_usuario


class DashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.emprendedor = crear_usuario("laura@test.com", "Laura", "emprendedor")
        cls.cliente = crear_usuario("maria@test.com", "María", "cliente")
        crear_producto("Torta de Chocolate", stock=10)

    def test_dashboard_emprendedor_muestra_metricas(self):
        self.client.force_login(self.emprendedor)
        response = self.client.get(reverse("core:dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "dashboard/index.html")
        self.assertContains(response, "Dashboard")

    def test_dashboard_cliente_muestra_catalogo(self):
        self.client.force_login(self.cliente)
        response = self.client.get(reverse("core:dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "dashboard/cliente.html")
        self.assertContains(response, "Torta de Chocolate")

    def test_dashboard_requiere_sesion(self):
        response = self.client.get(reverse("core:dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("usuarios:login"), response["Location"])


class SaludYErroresTests(TestCase):
    def test_health_endpoint(self):
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["estado"], "ok")
        self.assertEqual(data["base_datos"], "ok")

    def test_pagina_404_personalizada(self):
        response = self.client.get("/ruta-que-no-existe/")
        self.assertEqual(response.status_code, 404)

    def test_cabeceras_de_seguridad(self):
        response = self.client.get("/health/")
        self.assertEqual(response["X-Frame-Options"], "DENY")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")

    def test_csrf_protege_formularios(self):
        cliente = Client(enforce_csrf_checks=True)
        response = cliente.post(reverse("usuarios:logout"))
        self.assertEqual(response.status_code, 403)
