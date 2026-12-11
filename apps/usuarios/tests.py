"""Pruebas de autenticación, roles y API de usuarios."""
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.core.testing import crear_usuario
from apps.usuarios.forms import UsuarioCreateForm
from apps.usuarios.models import Empleado, Emprendedor, Usuario


class RolesYAutenticacionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.emprendedor = crear_usuario("laura@test.com", "Laura Gómez", "emprendedor")
        cls.empleado = crear_usuario("david@test.com", "David Ramírez", "empleado")
        cls.cliente = crear_usuario("maria@test.com", "María López", "cliente")

    def test_rol_derivado_del_perfil(self):
        self.assertEqual(self.emprendedor.rol, "emprendedor")
        self.assertEqual(self.empleado.rol, "empleado")
        self.assertEqual(self.cliente.rol, "cliente")
        self.assertTrue(self.emprendedor.es_emprendedor)
        self.assertFalse(self.cliente.es_empleado)

    def test_login_por_correo_redirige_al_dashboard(self):
        response = self.client.post(
            reverse("usuarios:login"),
            {"username": "laura@test.com", "password": "Clave12345"},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["user"].is_authenticated)
        self.assertContains(response, "Dashboard")

    def test_login_con_password_incorrecta_no_autentica(self):
        response = self.client.post(
            reverse("usuarios:login"),
            {"username": "laura@test.com", "password": "incorrecta"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["user"].is_authenticated)
        self.assertContains(response, "Correo o contraseña incorrectos.")

    def test_anonimo_es_redirigido_al_login(self):
        response = self.client.get(reverse("catalogo:productos"))
        self.assertRedirects(response, f"{reverse('usuarios:login')}?next=/productos/")

    def test_cliente_no_puede_entrar_a_reportes(self):
        self.client.force_login(self.cliente)
        response = self.client.get(reverse("reportes:index"))
        self.assertRedirects(response, reverse("core:dashboard"))

    def test_empleado_no_puede_gestionar_usuarios(self):
        self.client.force_login(self.empleado)
        response = self.client.get(reverse("usuarios:index"))
        self.assertRedirects(response, reverse("core:dashboard"))

    def test_emprendedor_puede_gestionar_usuarios(self):
        self.client.force_login(self.emprendedor)
        response = self.client.get(reverse("usuarios:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Laura Gómez")

    def test_api_token_con_credenciales_validas(self):
        response = self.client.post(
            "/api/v1/auth/token/",
            {"username": "laura@test.com", "password": "Clave12345"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("token", response.json())

    def test_usuario_valida_edad_coherente(self):
        usuario = Usuario(nombre="Prueba", correo="edad@test.com", fecha_nacimiento="2000-01-01", edad=10)
        with self.assertRaises(Exception):
            usuario.full_clean()

    def test_perfiles_uno_a_uno(self):
        self.assertTrue(Emprendedor.objects.filter(usuario=self.emprendedor).exists())
        self.assertTrue(Empleado.objects.filter(usuario=self.empleado).exists())

    def test_formulario_de_creacion_solo_ofrece_empleado_y_cliente(self):
        form = UsuarioCreateForm()
        self.assertEqual(list(form.fields["rol"].choices), [("empleado", "Empleado"), ("cliente", "Cliente")])

    def test_vista_rechaza_rol_emprendedor(self):
        self.client.force_login(self.emprendedor)
        response = self.client.post(
            reverse("usuarios:create"),
            {
                "nombre": "Nuevo Emprendedor",
                "correo": "nuevo@test.com",
                "fecha_nacimiento": "1995-05-05",
                "password1": "Clave12345",
                "password2": "Clave12345",
                "rol": "emprendedor",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Usuario.objects.filter(correo="nuevo@test.com").exists())

    def test_api_rechaza_rol_emprendedor(self):
        api = APIClient()
        api.force_authenticate(self.emprendedor)
        response = api.post(
            "/api/v1/usuarios/",
            {
                "nombre": "Nuevo Emprendedor",
                "correo": "nuevo@test.com",
                "password": "Clave12345",
                "rol": "emprendedor",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("rol", response.json()["detalles"])
        self.assertFalse(Usuario.objects.filter(correo="nuevo@test.com").exists())
