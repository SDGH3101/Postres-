"""Comando de carga inicial: usuarios, catálogo, ventas, gastos y presupuestos.

Replica los datos de ejemplo del proyecto Java (database/postres_java.sql) y
agrega información distribuida en el tiempo para que los reportes y filtros
tengan datos demostrables.

Uso:
    python manage.py seed_datos
    python manage.py seed_datos --limpiar   # elimina datos de negocio y recarga
"""
import random
from datetime import date, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.core.management import call_command
from django.db import transaction
from django.utils import timezone

from apps.catalogo.models import Categoria, Producto
from apps.finanzas.models import ComprasMenores, Gasto, Presupuesto
from apps.usuarios.models import Cliente, Empleado, Emprendedor, Usuario
from apps.ventas.models import Ingreso, Venta
from apps.ventas.services import registrar_venta

PASSWORD_DEMO = "password"

USUARIOS = [
    # correo, nombre, nacimiento, rol, extra
    ("laura@postres.com", "Laura Gómez", date(1990, 5, 14), "emprendedor", {"descripcion": "Postres Mariangel"}),
    ("david@postres.com", "David Ramírez", date(1996, 8, 22), "empleado", {"cargo": "Repostero", "salario": 1800000, "horas_trabajadas": 40}),
    ("carla@postres.com", "Carla Mendoza", date(1998, 2, 9), "empleado", {"cargo": "Atención al cliente", "salario": 1500000, "horas_trabajadas": 36}),
    ("maria@email.com", "María Fernanda López", date(1995, 11, 3), "cliente", {}),
    ("andres@email.com", "Andrés Pérez", date(1992, 7, 19), "cliente", {}),
]

CATEGORIAS = ["Lácteos", "Harinas", "Azúcares", "Frutas", "Chocolates", "Esencias", "Otros"]

PRODUCTOS = [
    # descripcion, tipo, categoria, precio, stock, stock_minimo, dias_caducidad
    ("Torta de Chocolate", "postre", "Harinas", 85000, 60, 8, 12),
    ("Cupcakes x6", "postre", "Azúcares", 32000, 90, 12, 8),
    ("Cheesecake de Fresas", "postre", "Lácteos", 68000, 50, 6, 6),
    ("Macarons x12", "postre", "Chocolates", 45000, 70, 10, 15),
    ("Brownie de Nuez", "postre", "Chocolates", 28000, 100, 15, 10),
    ("Torta de Tres Leches", "postre", "Esencias", 75000, 45, 6, 5),
    ("Limonada Natural", "bebida", "Frutas", 8000, 150, 20, 4),
    ("Café con Leche", "bebida", "Lácteos", 5000, 200, 25, 30),
    ("Galletas de Avena x8", "postre", "Harinas", 18000, 80, 12, 20),
    ("Mousse de Maracuyá", "postre", "Frutas", 22000, 40, 8, 3),
    ("Trufas de Coco x6", "postre", "Chocolates", 25000, 55, 10, 18),
    ("Aromática de Frutos Rojos", "bebida", "Esencias", 6500, 120, 20, 60),
]

GASTOS = [
    ("Compra de harina y azúcar", "Insumos y materia prima de repostería", 320000, 5),
    ("Leche y crema para repostería", "Insumos y materia prima de repostería", 280000, 12),
    ("Empaques y cajas para tortas", "Empaques, cajas y desechables", 190000, 18),
    ("Servicio de energía", "Servicios públicos (luz, agua, gas, internet)", 145000, 25),
    ("Transporte de pedidos", "Transporte, domicilios y logística", 95000, 33),
    ("Fresas y frutos rojos", "Insumos y materia prima de repostería", 210000, 40),
    ("Mantenimiento de refrigerador", "Mantenimiento y utensilios / equipos", 260000, 52),
    ("Publicidad en redes sociales", "Marketing, publicidad y empaque promocional", 150000, 61),
    ("Chocolate belga", "Insumos y materia prima de repostería", 340000, 70),
    ("Arriendo del local", "Gastos operativos / menores varios", 900000, 80),
    ("Insumos de aseo", "Limpieza y desinfección", 60000, 92),
    ("Herramientas de repostería", "Mantenimiento y utensilios / equipos", 175000, 105),
]

# descripcion, monto, categoría de catálogo, categoría de gasto, días atrás
COMPRAS = [
    ("Fresas 2 kg", 24000, "Frutas", "Insumos y materia prima de repostería", 3),
    ("Esencias de vainilla", 18000, "Esencias", "Insumos y materia prima de repostería", 9),
    ("Colorantes alimentarios", 22000, "Otros", "Insumos y materia prima de repostería", 15),
    ("Mantequilla 1 kg", 19500, "Lácteos", "Insumos y materia prima de repostería", 22),
    ("Azúcar glas", 12000, "Azúcares", "Insumos y materia prima de repostería", 30),
    ("Harina de trigo 5 kg", 26000, "Harinas", "Insumos y materia prima de repostería", 38),
    ("Cacao en polvo", 21000, "Chocolates", "Insumos y materia prima de repostería", 47),
    ("Cajas para cupcakes", 16000, "Otros", "Empaques, cajas y desechables", 55),
]


class Command(BaseCommand):
    help = "Carga datos iniciales de demostración (usuarios, catálogo, ventas, gastos y presupuestos)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--limpiar",
            action="store_true",
            help="Elimina ventas, ingresos, gastos, compras y presupuestos antes de recargar.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        if options["limpiar"]:
            self.stdout.write(self.style.WARNING("Limpiando datos de negocio..."))
            Ingreso.objects.all().delete()
            Venta.objects.all().delete()
            Gasto.objects.all().delete()
            ComprasMenores.objects.all().delete()
            Presupuesto.objects.all().delete()
            self.stdout.write("Datos de negocio eliminados (el stock no se revierte automáticamente).")

        usuarios = self._crear_usuarios()
        categorias = self._crear_categorias()
        productos = self._crear_productos(categorias)
        self._crear_ventas(usuarios, productos)
        self._crear_finanzas(usuarios["laura@postres.com"].emprendedor, categorias)
        self._crear_recetas()
        self._resumen()

    # ------------------------------------------------------------------
    def _crear_usuarios(self) -> dict[str, Usuario]:
        resultado = {}
        for correo, nombre, nacimiento, rol, extra in USUARIOS:
            usuario = Usuario.objects.filter(correo=correo).first()
            if not usuario:
                usuario = Usuario.objects.create_user(
                    correo=correo,
                    nombre=nombre,
                    password=PASSWORD_DEMO,
                    fecha_nacimiento=nacimiento,
                    registro=timezone.localdate() - timedelta(days=180),
                )
                self.stdout.write(f"  + Usuario {correo} ({rol})")
            if rol == "emprendedor" and not hasattr(usuario, "emprendedor"):
                Emprendedor.objects.create(usuario=usuario, **extra)
            elif rol == "empleado" and not hasattr(usuario, "empleado"):
                Empleado.objects.create(usuario=usuario, **extra)
            elif rol == "cliente" and not hasattr(usuario, "cliente"):
                Cliente.objects.create(usuario=usuario)
            resultado[correo] = usuario

        admin = Usuario.objects.filter(correo="admin@postres.com").first()
        if not admin:
            admin = Usuario.objects.create_superuser(
                correo="admin@postres.com",
                nombre="Administrador",
                password="Admin12345",
                is_staff=True,
                is_superuser=True,
            )
            Emprendedor.objects.create(usuario=admin, descripcion="Administración del sistema")
            self.stdout.write("  + Superusuario admin@postres.com / Admin12345")
        resultado["admin@postres.com"] = admin
        return resultado

    def _crear_categorias(self) -> dict[str, Categoria]:
        categorias = {}
        for nombre in CATEGORIAS:
            categoria, creada = Categoria.objects.get_or_create(nombre_categoria=nombre)
            if creada:
                self.stdout.write(f"  + Categoría {nombre}")
            categorias[nombre] = categoria
        return categorias

    def _crear_productos(self, categorias) -> list[Producto]:
        hoy = timezone.localdate()
        productos = []
        for descripcion, tipo, categoria, precio, stock, minimo, dias in PRODUCTOS:
            producto = Producto.objects.filter(descripcion=descripcion).first()
            if not producto:
                producto = Producto.objects.create(
                    descripcion=descripcion,
                    tipo=tipo,
                    categoria=categorias[categoria],
                    precio=Decimal(precio),
                    stock=stock,
                    stock_minimo=minimo,
                    fecha_caducidad=hoy + timedelta(days=dias),
                )
                self.stdout.write(f"  + Producto {descripcion}")
            productos.append(producto)
        return productos

    def _crear_ventas(self, usuarios, productos):
        if Venta.objects.exists():
            self.stdout.write(self.style.WARNING("Ya existen ventas: se omite la generación de ventas."))
            return

        empleados = [usuarios["david@postres.com"].empleado, usuarios["carla@postres.com"].empleado]
        clientes = [usuarios["maria@email.com"].cliente, usuarios["andres@email.com"].cliente, None]
        rnd = random.Random(42)
        hoy = timezone.localdate()
        medios = ["efectivo", "transferencia_nequi", "tarjeta_debito", "tarjeta_credito", "transferencia_bancaria"]
        estados = ["pagado", "pagado", "pagado", "entregado", "entregado", "pendiente"]

        total_ventas = 0
        for i in range(48):
            fecha = hoy - timedelta(days=rnd.randint(0, 89))
            empleado = rnd.choice(empleados)
            seleccion = rnd.sample(productos, k=rnd.randint(1, 3))
            items = [
                {"producto_id": p.pk, "cantidad": rnd.randint(1, 3)}
                for p in seleccion
            ]
            cliente = rnd.choice(clientes) if rnd.random() < 0.45 else None
            try:
                venta = registrar_venta(
                    empleado_id=empleado.pk,
                    fecha=fecha,
                    medio_pago=rnd.choice(medios),
                    estado=rnd.choice(estados),
                    cliente_id=cliente.pk if cliente else None,
                    items=items,
                )
                total_ventas += 1
            except Exception as exc:  # noqa: BLE001
                self.stdout.write(self.style.WARNING(f"  ! Venta {i + 1} omitida: {exc}"))
        self.stdout.write(f"  + {total_ventas} ventas generadas (con ingresos y stock descontado)")

    def _crear_finanzas(self, emprendedor, categorias):
        if not Gasto.objects.exists():
            hoy = timezone.localdate()
            for descripcion, categoria, monto, dias in GASTOS:
                Gasto.objects.create(
                    descripcion=descripcion,
                    categoria=categoria,
                    fecha=hoy - timedelta(days=dias),
                    monto=Decimal(monto),
                    presupuesto=Decimal(monto) * Decimal("1.10"),
                    emprendedor=emprendedor,
                )
            self.stdout.write(f"  + {len(GASTOS)} gastos registrados")

        if not ComprasMenores.objects.exists():
            hoy = timezone.localdate()
            for descripcion, monto, categoria, categoria_gasto, dias in COMPRAS:
                ComprasMenores.objects.create(
                    descripcion=descripcion,
                    fecha=hoy - timedelta(days=dias),
                    monto=Decimal(monto),
                    categoria=categorias.get(categoria),
                    categoria_gasto=categoria_gasto,
                    emprendedor=emprendedor,
                )
            self.stdout.write(f"  + {len(COMPRAS)} compras menores registradas")

        if not Presupuesto.objects.exists():
            hoy = timezone.localdate()
            Presupuesto.objects.create(
                emprendedor=emprendedor,
                tipo=Presupuesto.TIPO_MENSUAL,
                monto=Decimal("4000000"),
                fecha_inicio=hoy.replace(day=1),
                activo=True,
            )
            Presupuesto.objects.create(
                emprendedor=emprendedor,
                tipo=Presupuesto.TIPO_ANUAL,
                monto=Decimal("40000000"),
                fecha_inicio=date(hoy.year, 1, 1),
                activo=True,
            )
            self.stdout.write("  + 2 presupuestos creados (mensual y anual)")

    def _crear_recetas(self):
        self.stdout.write("")
        self.stdout.write("Cargando materias primas y recetas iniciales...")
        call_command("cargar_recetas_iniciales", verbosity=0)

    def _resumen(self):
        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("Carga inicial completada."))
        self.stdout.write(
            f"  Usuarios: {Usuario.objects.count()} · Categorías: {Categoria.objects.count()} · "
            f"Productos: {Producto.objects.count()}"
        )
        self.stdout.write(
            f"  Ventas: {Venta.objects.count()} · Ingresos: {Ingreso.objects.count()} · "
            f"Gastos: {Gasto.objects.count()} · Compras: {ComprasMenores.objects.count()}"
        )
        self.stdout.write("")
        self.stdout.write("Usuarios de prueba (contraseña: password):")
        self.stdout.write("  laura@postres.com   -> emprendedor")
        self.stdout.write("  david@postres.com   -> empleado")
        self.stdout.write("  carla@postres.com   -> empleado")
        self.stdout.write("  maria@email.com     -> cliente")
        self.stdout.write("  andres@email.com    -> cliente")
        self.stdout.write("Admin: admin@postres.com / Admin12345")
