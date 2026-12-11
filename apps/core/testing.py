"""Utilidades compartidas por las pruebas automatizadas del proyecto."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from apps.catalogo.models import Categoria, Producto
from apps.usuarios.models import Cliente, Empleado, Emprendedor, Usuario


def crear_usuario(correo: str, nombre: str = "Usuario de prueba", rol: str = "cliente", password: str = "Clave12345"):
    """Crea un usuario con el perfil que corresponde a su rol."""
    usuario = Usuario.objects.create_user(correo=correo, nombre=nombre, password=password)
    if rol == "emprendedor":
        Emprendedor.objects.create(usuario=usuario, descripcion="Negocio de prueba")
    elif rol == "empleado":
        Empleado.objects.create(usuario=usuario, cargo="Repostero", salario=Decimal("1500000"), horas_trabajadas=40)
    elif rol == "cliente":
        Cliente.objects.create(usuario=usuario)
    else:
        raise ValueError(f"Rol no soportado: {rol}")
    return usuario


def crear_categoria(nombre: str = "Postres") -> Categoria:
    return Categoria.objects.create(nombre_categoria=nombre)


def crear_producto(
    descripcion: str = "Torta de prueba",
    precio: str | Decimal = "10000",
    stock: int = 20,
    categoria: Categoria | None = None,
    tipo: str = Producto.TIPO_POSTRE,
    dias_caducidad: int | None = 10,
    stock_minimo: int = 5,
) -> Producto:
    return Producto.objects.create(
        descripcion=descripcion,
        tipo=tipo,
        categoria=categoria,
        precio=Decimal(str(precio)),
        stock=stock,
        stock_minimo=stock_minimo,
        fecha_caducidad=timezone.localdate() + timedelta(days=dias_caducidad) if dias_caducidad is not None else None,
    )
