"""Pruebas de integraciones: envío HTTP real de notificaciones y errores controlados."""
import json
from unittest.mock import Mock, patch

import requests
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.core.exceptions import ErrorServicioExterno
from apps.core.testing import crear_usuario
from apps.integraciones.models import IntegracionLog, Notificacion
from apps.integraciones.services import NotificacionService

WEBHOOK = "https://hooks.example.com/notify"


def respuesta_exitosa(codigo=200):
    return Mock(status_code=codigo, raise_for_status=Mock(return_value=None))


class NotificacionServiceTests(TestCase):
    @override_settings(
        NOTIFICACIONES_MODO="real",
        NOTIFICACIONES_WEBHOOK_URL=WEBHOOK,
        NOTIFICACIONES_WEBHOOK_TOKEN="secreto",
        NOTIFICACIONES_REMITENTE="Postres",
        HTTP_TIMEOUT=8,
    )
    @patch("apps.integraciones.services.requests.post")
    def test_envio_real_envia_json_con_firma_y_registra_exito(self, mock_post):
        mock_post.return_value = respuesta_exitosa(200)

        notificacion = NotificacionService().enviar(
            "maria@test.com", "Pedido entregado", Notificacion.CANAL_EMAIL
        )

        self.assertEqual(notificacion.estado, Notificacion.ESTADO_ENVIADA)
        self.assertEqual(notificacion.proveedor, "hooks.example.com")
        self.assertTrue(notificacion.referencia.startswith("MSG-"))

        args, kwargs = mock_post.call_args
        self.assertEqual(args[0], WEBHOOK)
        self.assertEqual(kwargs["timeout"], 8)
        headers = kwargs["headers"]
        self.assertEqual(headers["Content-Type"], "application/json")
        self.assertEqual(headers["Authorization"], "Bearer secreto")
        self.assertTrue(headers["X-Webhook-Signature"].startswith("sha256="))
        cuerpo = json.loads(kwargs["data"].decode("utf-8"))
        self.assertEqual(cuerpo["canal"], Notificacion.CANAL_EMAIL)
        self.assertEqual(cuerpo["destinatario"], "maria@test.com")
        self.assertEqual(cuerpo["mensaje"], "Pedido entregado")
        self.assertEqual(cuerpo["remitente"], "Postres")
        self.assertEqual(cuerpo["referencia"], notificacion.referencia)

        log = IntegracionLog.objects.get()
        self.assertEqual(log.servicio, "notificaciones")
        self.assertEqual(log.estado, IntegracionLog.ESTADO_EXITO)
        self.assertEqual(log.metodo, "POST")
        self.assertEqual(log.codigo_http, 200)

    @override_settings(NOTIFICACIONES_MODO="simulado", NOTIFICACIONES_WEBHOOK_URL=WEBHOOK)
    @patch("apps.integraciones.services.requests.post")
    def test_modo_simulado_explicito_no_hace_http(self, mock_post):
        notificacion = NotificacionService().enviar("3001234567", "Pedido listo")

        self.assertEqual(notificacion.estado, Notificacion.ESTADO_SIMULADA)
        self.assertEqual(notificacion.proveedor, "simulado")
        mock_post.assert_not_called()
        log = IntegracionLog.objects.get()
        self.assertIn("NOTIFICACIONES_MODO=simulado", log.respuesta_resumen)

    @override_settings(NOTIFICACIONES_MODO="real", NOTIFICACIONES_WEBHOOK_URL="")
    @patch("apps.integraciones.services.requests.post")
    def test_modo_real_sin_url_falla_controlado(self, mock_post):
        with self.assertRaises(ErrorServicioExterno) as contexto:
            NotificacionService().enviar("3001234567", "Pedido listo")

        self.assertIn("NOTIFICACIONES_WEBHOOK_URL", str(contexto.exception))
        mock_post.assert_not_called()
        notificacion = Notificacion.objects.get()
        self.assertEqual(notificacion.estado, Notificacion.ESTADO_FALLIDA)
        log = IntegracionLog.objects.get()
        self.assertEqual(log.estado, IntegracionLog.ESTADO_ERROR)

    @override_settings(
        NOTIFICACIONES_MODO="real", NOTIFICACIONES_WEBHOOK_URL="ftp://hooks.example.com/notify"
    )
    @patch("apps.integraciones.services.requests.post")
    def test_url_invalida_falla_controlado(self, mock_post):
        with self.assertRaises(ErrorServicioExterno):
            NotificacionService().enviar("3001234567", "Pedido listo")

        mock_post.assert_not_called()
        self.assertEqual(Notificacion.objects.get().estado, Notificacion.ESTADO_FALLIDA)

    @override_settings(NOTIFICACIONES_MODO="misterio")
    def test_modo_desconocido_falla_controlado(self):
        with self.assertRaises(ErrorServicioExterno) as contexto:
            NotificacionService().enviar("3001234567", "Pedido listo")

        self.assertIn("NOTIFICACIONES_MODO", str(contexto.exception))
        self.assertEqual(Notificacion.objects.get().estado, Notificacion.ESTADO_FALLIDA)

    @override_settings(
        NOTIFICACIONES_MODO="real", NOTIFICACIONES_WEBHOOK_URL=WEBHOOK, HTTP_TIMEOUT=8
    )
    @patch("apps.integraciones.services.requests.post")
    def test_timeout_registra_fallo_y_lanza_error(self, mock_post):
        mock_post.side_effect = requests.Timeout("timeout")

        with self.assertRaises(ErrorServicioExterno):
            NotificacionService().enviar("3001234567", "Pedido listo")

        mock_post.assert_called_once()
        self.assertEqual(Notificacion.objects.get().estado, Notificacion.ESTADO_FALLIDA)
        log = IntegracionLog.objects.get()
        self.assertEqual(log.estado, IntegracionLog.ESTADO_ERROR)
        self.assertIsNone(log.codigo_http)
        self.assertIn("timeout", log.error)

    @override_settings(
        NOTIFICACIONES_MODO="real", NOTIFICACIONES_WEBHOOK_URL=WEBHOOK, HTTP_TIMEOUT=8
    )
    @patch("apps.integraciones.services.requests.post")
    def test_http_5xx_registra_codigo_y_lanza_error(self, mock_post):
        respuesta = respuesta_exitosa(500)
        respuesta.raise_for_status.side_effect = requests.HTTPError(
            "500 Server Error", response=Mock(status_code=500)
        )
        mock_post.return_value = respuesta

        with self.assertRaises(ErrorServicioExterno):
            NotificacionService().enviar("3001234567", "Pedido listo")

        log = IntegracionLog.objects.get()
        self.assertEqual(log.estado, IntegracionLog.ESTADO_ERROR)
        self.assertEqual(log.codigo_http, 500)
        self.assertEqual(Notificacion.objects.get().estado, Notificacion.ESTADO_FALLIDA)

    def test_datos_invalidos(self):
        with self.assertRaises(ValueError):
            NotificacionService().enviar("", "mensaje")
        with self.assertRaises(ValueError):
            NotificacionService().enviar("destino", "")
        with self.assertRaises(ValueError):
            NotificacionService().enviar("destino", "mensaje", "canal_inexistente")


class IntegracionesApiYWebTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.emprendedor = crear_usuario("laura@test.com", "Laura", "emprendedor")
        cls.empleado = crear_usuario("david@test.com", "David", "empleado")

    def setUp(self):
        self.api = APIClient()

    @override_settings(NOTIFICACIONES_MODO="real", NOTIFICACIONES_WEBHOOK_URL=WEBHOOK)
    @patch("apps.integraciones.services.requests.post")
    def test_api_notificar_real_devuelve_201(self, mock_post):
        mock_post.return_value = respuesta_exitosa()
        self.api.force_authenticate(self.emprendedor)

        response = self.api.post(
            "/api/v1/integraciones/notificar/",
            {"destinatario": "3001234567", "mensaje": "Pedido listo", "canal": "whatsapp"},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["estado"], Notificacion.ESTADO_ENVIADA)
        self.assertEqual(Notificacion.objects.count(), 1)

    @override_settings(NOTIFICACIONES_MODO="simulado")
    def test_api_notificar_simulado_devuelve_201(self):
        self.api.force_authenticate(self.emprendedor)

        response = self.api.post(
            "/api/v1/integraciones/notificar/",
            {"destinatario": "3001234567", "mensaje": "Pedido listo", "canal": "sms"},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["estado"], Notificacion.ESTADO_SIMULADA)

    @override_settings(NOTIFICACIONES_MODO="real", NOTIFICACIONES_WEBHOOK_URL="")
    def test_api_notificar_sin_webhook_devuelve_502(self):
        self.api.force_authenticate(self.emprendedor)

        response = self.api.post(
            "/api/v1/integraciones/notificar/",
            {"destinatario": "3001234567", "mensaje": "Pedido listo"},
            format="json",
        )

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()["codigo"], "servicio_externo_no_disponible")
        self.assertEqual(Notificacion.objects.get().estado, Notificacion.ESTADO_FALLIDA)

    @override_settings(NOTIFICACIONES_MODO="simulado")
    def test_api_notificar_solo_emprendedor(self):
        self.api.force_authenticate(self.empleado)

        response = self.api.post(
            "/api/v1/integraciones/notificar/",
            {"destinatario": "3001234567", "mensaje": "Pedido listo"},
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(Notificacion.objects.exists())

    def test_vista_web_integraciones_muestra_modo_y_webhook(self):
        self.client.force_login(self.emprendedor)

        response = self.client.get("/integraciones/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Integraciones externas")
        self.assertContains(response, "Estado de notificaciones")

    @override_settings(NOTIFICACIONES_MODO="real", NOTIFICACIONES_WEBHOOK_URL=WEBHOOK)
    @patch("apps.integraciones.services.requests.post")
    def test_vista_web_envia_notificacion_real(self, mock_post):
        mock_post.return_value = respuesta_exitosa()
        self.client.force_login(self.emprendedor)

        response = self.client.post(
            "/integraciones/notificar/",
            {"destinatario": "3001234567", "mensaje": "Pedido listo", "canal": "sms"},
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Notificacion.objects.get().estado, Notificacion.ESTADO_ENVIADA)

    @override_settings(NOTIFICACIONES_MODO="real", NOTIFICACIONES_WEBHOOK_URL="")
    def test_vista_web_fallo_configuracion_devuelve_502(self):
        self.client.force_login(self.emprendedor)

        response = self.client.post(
            "/integraciones/notificar/",
            {"destinatario": "3001234567", "mensaje": "Pedido listo"},
        )

        self.assertEqual(response.status_code, 502)
        self.assertContains(response, "NOTIFICACIONES_WEBHOOK_URL", status_code=502)
        self.assertEqual(Notificacion.objects.get().estado, Notificacion.ESTADO_FALLIDA)
