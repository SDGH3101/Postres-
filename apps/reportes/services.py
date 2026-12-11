"""Consultas avanzadas, reportes y estadísticas (Django ORM puro)."""
from __future__ import annotations

import calendar
import csv
import io
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from django.db.models import Avg, Count, DecimalField, F, Q, Sum, Value
from django.db.models.functions import Coalesce, TruncDay, TruncMonth, TruncWeek, TruncYear
from django.utils import timezone

from apps.catalogo.models import Categoria, Producto
from apps.finanzas.models import ComprasMenores, Gasto
from apps.usuarios.models import Cliente, Empleado
from apps.ventas.models import DetalleVenta, Ingreso, Venta

CERO = Decimal("0.00")


def _d(valor) -> Decimal:
    return Decimal(valor or 0)


def _money(valor) -> Decimal:
    return _d(valor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class FiltrosVenta:
    """Filtros multicriterio combinables. None = sin restricción."""

    fecha_inicio: date | None = None
    fecha_fin: date | None = None
    categoria: int | None = None
    empleado: int | None = None
    producto: int | None = None
    medio_pago: str | None = None
    estado: str | None = None
    cliente: int | None = None
    buscar: str | None = None

    def con_fechas(self, inicio: date | None, fin: date | None) -> "FiltrosVenta":
        return replace(self, fecha_inicio=inicio, fecha_fin=fin)

    @property
    def tiene_filtros(self) -> bool:
        return any(
            [
                self.fecha_inicio,
                self.fecha_fin,
                self.categoria,
                self.empleado,
                self.producto,
                self.medio_pago,
                self.estado,
                self.cliente,
                self.buscar,
            ]
        )


def ventas_filtradas(filtros: FiltrosVenta | None = None):
    """Queryset de ventas con filtros combinables, sin duplicados por joins."""
    filtros = filtros or FiltrosVenta()
    qs = Venta.objects.select_related(
        "empleado__usuario", "cliente__usuario"
    ).prefetch_related("detalles__producto__categoria")

    if filtros.fecha_inicio:
        qs = qs.filter(fecha__gte=filtros.fecha_inicio)
    if filtros.fecha_fin:
        qs = qs.filter(fecha__lte=filtros.fecha_fin)
    if filtros.empleado:
        qs = qs.filter(empleado_id=filtros.empleado)
    if filtros.cliente:
        qs = qs.filter(cliente_id=filtros.cliente)
    if filtros.medio_pago:
        qs = qs.filter(medio_pago=filtros.medio_pago)
    if filtros.estado:
        qs = qs.filter(estado=filtros.estado)

    # Subconsultas para no duplicar la venta al filtrar por líneas de detalle.
    if filtros.categoria:
        ventas_categoria = DetalleVenta.objects.filter(
            producto__categoria_id=filtros.categoria
        ).values("venta_id")
        qs = qs.filter(id_venta__in=ventas_categoria)
    if filtros.producto:
        ventas_producto = DetalleVenta.objects.filter(producto_id=filtros.producto).values("venta_id")
        qs = qs.filter(id_venta__in=ventas_producto)
    if filtros.buscar:
        texto = filtros.buscar.strip()
        qs = qs.filter(
            Q(empleado__usuario__nombre__icontains=texto)
            | Q(cliente__usuario__nombre__icontains=texto)
            | Q(cliente_nombre__icontains=texto)
            | Q(id_venta__in=DetalleVenta.objects.filter(
                producto__descripcion__icontains=texto
            ).values("venta_id"))
        )

    return qs.order_by("-fecha", "-id_venta")


def ventas_detalladas(filtros: FiltrosVenta | None = None) -> list[dict]:
    filas = []
    for venta in ventas_filtradas(filtros):
        filas.append(
            {
                "id_venta": venta.id_venta,
                "fecha": venta.fecha,
                "empleado": venta.empleado.usuario.nombre,
                "cliente": venta.nombre_cliente,
                "estado": venta.get_estado_display(),
                "medio_pago": venta.get_medio_pago_display(),
                "productos": venta.resumen_productos,
                "cantidad": venta.cantidad_items,
                "total": venta.total,
            }
        )
    return filas


def calcular_kpis(filtros: FiltrosVenta | None = None) -> dict:
    filtros = filtros or FiltrosVenta()
    qs = ventas_filtradas(filtros)
    agg = qs.aggregate(
        ingresos=Coalesce(Sum("total"), Value(CERO, output_field=DecimalField(max_digits=14, decimal_places=2))),
        ticket=Coalesce(Avg("total"), Value(CERO, output_field=DecimalField(max_digits=14, decimal_places=2))),
        numero_ventas=Count("id_venta"),
    )
    filtro_gastos = Q()
    if filtros.fecha_inicio:
        filtro_gastos &= Q(fecha__gte=filtros.fecha_inicio)
    if filtros.fecha_fin:
        filtro_gastos &= Q(fecha__lte=filtros.fecha_fin)
    gastos = _d(Gasto.objects.filter(filtro_gastos).aggregate(t=Sum("monto"))["t"]) + _d(
        ComprasMenores.objects.filter(filtro_gastos).aggregate(t=Sum("monto"))["t"]
    )
    ingresos = _money(agg["ingresos"])
    utilidad = _money(ingresos - gastos)
    margen = CERO if ingresos == 0 else _money(utilidad * 100 / ingresos)
    return {
        "ingresos": ingresos,
        "gastos": _money(gastos),
        "utilidad": utilidad,
        "margen": margen,
        "ticket": _money(agg["ticket"]),
        "numero_ventas": agg["numero_ventas"],
    }


PERIODOS = ("diario", "semanal", "mensual", "anual")


def _rango_por_periodo(periodo: str, hoy: date | None = None) -> tuple[date | None, date | None]:
    hoy = hoy or timezone.localdate()
    if periodo == "diario":
        return hoy - timedelta(days=30), hoy
    if periodo == "semanal":
        return hoy - timedelta(weeks=16), hoy
    if periodo == "mensual":
        return hoy - timedelta(days=365), hoy
    return None, None


def _trunc(periodo: str):
    return {
        "diario": TruncDay("fecha"),
        "semanal": TruncWeek("fecha"),
        "mensual": TruncMonth("fecha"),
        "anual": TruncYear("fecha"),
    }.get(periodo, TruncMonth("fecha"))


def _etiqueta_periodo(valor: date, periodo: str) -> str:
    if periodo == "diario":
        return valor.strftime("%d-%m-%Y")
    if periodo == "semanal":
        iso = valor.isocalendar()
        return f"Sem {iso.week:02d} - {iso.year}"
    if periodo == "mensual":
        return valor.strftime("%m-%Y")
    return str(valor.year)


def _periodo_normalizado(periodo: str | None) -> str:
    return periodo if periodo in PERIODOS else "mensual"


def ventas_por_periodo(periodo: str = "mensual", filtros: FiltrosVenta | None = None) -> list[dict]:
    periodo = _periodo_normalizado(periodo)
    filtros = filtros or FiltrosVenta()
    inicio, fin = _rango_por_periodo(periodo)
    # Los filtros de fecha del usuario tienen prioridad; el rango por periodo
    # solo actúa como ventana por defecto.
    if not filtros.fecha_inicio and inicio:
        filtros = filtros.con_fechas(inicio, filtros.fecha_fin or fin)
    filas = (
        ventas_filtradas(filtros)
        .annotate(periodo=_trunc(periodo))
        .values("periodo")
        .annotate(
            total_ventas=Count("id_venta"),
            ingresos=Coalesce(Sum("total"), Value(CERO, output_field=DecimalField(max_digits=14, decimal_places=2))),
            ticket_promedio=Coalesce(Avg("total"), Value(CERO, output_field=DecimalField(max_digits=14, decimal_places=2))),
        )
        .order_by("periodo")
    )
    return [
        {
            "periodo": _etiqueta_periodo(f["periodo"], periodo),
            "clave": f["periodo"],
            "total_ventas": f["total_ventas"],
            "ingresos": _money(f["ingresos"]),
            "ticket_promedio": _money(f["ticket_promedio"]),
        }
        for f in filas
    ]


def gastos_por_categoria(filtros: FiltrosVenta | None = None) -> list[dict]:
    filtros = filtros or FiltrosVenta()
    qs = Gasto.objects.all()
    if filtros.fecha_inicio:
        qs = qs.filter(fecha__gte=filtros.fecha_inicio)
    if filtros.fecha_fin:
        qs = qs.filter(fecha__lte=filtros.fecha_fin)
    return list(
        qs.values("categoria")
        .annotate(
            cantidad=Count("id_gasto"),
            total=Coalesce(Sum("monto"), Value(CERO, output_field=DecimalField(max_digits=14, decimal_places=2))),
            promedio=Coalesce(Avg("monto"), Value(CERO, output_field=DecimalField(max_digits=14, decimal_places=2))),
        )
        .order_by("-total")
    )


def productos_mas_vendidos(filtros: FiltrosVenta | None = None, limite: int = 10) -> list[dict]:
    filtros = filtros or FiltrosVenta()
    ventas = ventas_filtradas(filtros)
    return list(
        DetalleVenta.objects.filter(venta__in=ventas)
        .values(
            "producto_id",
            "producto__descripcion",
            "producto__precio",
            "producto__stock",
            "producto__categoria__nombre_categoria",
        )
        .annotate(
            cantidad_vendida=Sum("cantidad"),
            veces_vendido=Count("venta_id", distinct=True),
            ingresos=Coalesce(Sum("subtotal"), Value(CERO, output_field=DecimalField(max_digits=14, decimal_places=2))),
        )
        .order_by("-cantidad_vendida", "-ingresos")[:limite]
    )


def ventas_por_categoria(filtros: FiltrosVenta | None = None) -> list[dict]:
    filtros = filtros or FiltrosVenta()
    ventas = ventas_filtradas(filtros)
    filas = (
        DetalleVenta.objects.filter(venta__in=ventas)
        .values("producto__categoria__id_categoria", "producto__categoria__nombre_categoria")
        .annotate(
            cantidad=Sum("cantidad"),
            ingresos=Coalesce(Sum("subtotal"), Value(CERO, output_field=DecimalField(max_digits=14, decimal_places=2))),
            ventas=Count("venta_id", distinct=True),
        )
        .order_by("-ingresos")
    )
    resultado = []
    for f in filas:
        resultado.append(
            {
                "categoria": f["producto__categoria__nombre_categoria"] or "Sin categoría",
                "categoria_id": f["producto__categoria__id_categoria"],
                "cantidad": f["cantidad"],
                "ingresos": _money(f["ingresos"]),
                "ventas": f["ventas"],
            }
        )
    return resultado


def ventas_por_empleado(filtros: FiltrosVenta | None = None) -> list[dict]:
    filtros = filtros or FiltrosVenta()
    ventas = ventas_filtradas(filtros)
    filas = (
        Empleado.objects.select_related("usuario")
        .annotate(
            total_ventas=Count("ventas", filter=Q(ventas__in=ventas)),
            ingresos=Coalesce(
                Sum("ventas__total", filter=Q(ventas__in=ventas)),
                Value(CERO, output_field=DecimalField(max_digits=14, decimal_places=2)),
            ),
            ticket_promedio=Coalesce(
                Avg("ventas__total", filter=Q(ventas__in=ventas)),
                Value(CERO, output_field=DecimalField(max_digits=14, decimal_places=2)),
            ),
        )
        .values("usuario_id", "usuario__nombre", "cargo", "total_ventas", "ingresos", "ticket_promedio")
        .order_by("-ingresos")
    )
    return [
        {
            "id": f["usuario_id"],
            "empleado": f["usuario__nombre"],
            "cargo": f["cargo"],
            "total_ventas": f["total_ventas"],
            "ingresos": _money(f["ingresos"]),
            "ticket_promedio": _money(f["ticket_promedio"]),
        }
        for f in filas
    ]


def productos_sin_rotacion() -> list[Producto]:
    return list(
        Producto.objects.annotate(veces_vendido=Count("detalles_venta"))
        .filter(veces_vendido=0)
        .order_by("descripcion")
    )


def balance_ventas_gastos(periodo: str = "mensual", filtros: FiltrosVenta | None = None) -> list[dict]:
    periodo = _periodo_normalizado(periodo)
    filtros = filtros or FiltrosVenta()
    inicio, fin = _rango_por_periodo(periodo)
    if not filtros.fecha_inicio and inicio:
        filtros = filtros.con_fechas(inicio, filtros.fecha_fin or fin)

    ventas = ventas_por_periodo(periodo, filtros)
    gastos_qs = Gasto.objects.all()
    compras_qs = ComprasMenores.objects.all()
    if filtros.fecha_inicio:
        gastos_qs = gastos_qs.filter(fecha__gte=filtros.fecha_inicio)
        compras_qs = compras_qs.filter(fecha__gte=filtros.fecha_inicio)
    if filtros.fecha_fin:
        gastos_qs = gastos_qs.filter(fecha__lte=filtros.fecha_fin)
        compras_qs = compras_qs.filter(fecha__lte=filtros.fecha_fin)

    salidas: dict[str, Decimal] = {}
    for qs in (gastos_qs, compras_qs):
        for fila in qs.annotate(periodo=_trunc(periodo)).values("periodo").annotate(
            total=Sum("monto")
        ):
            etiqueta = _etiqueta_periodo(fila["periodo"], periodo)
            salidas[etiqueta] = salidas.get(etiqueta, CERO) + _d(fila["total"])

    # Se ordena por la clave temporal real (date/datetime), no por la etiqueta.
    claves: dict[str, object] = {v["periodo"]: v["clave"] for v in ventas}
    for qs in (gastos_qs, compras_qs):
        for fila in qs.annotate(periodo=_trunc(periodo)).values("periodo").annotate(total=Sum("monto")):
            claves.setdefault(_etiqueta_periodo(fila["periodo"], periodo), fila["periodo"])

    filas = []
    for etiqueta in sorted(claves, key=lambda e: (claves[e] is None, claves[e] or e)):
        ingresos = next((v["ingresos"] for v in ventas if v["periodo"] == etiqueta), CERO)
        gasto = _money(salidas.get(etiqueta, CERO))
        filas.append(
            {
                "periodo": etiqueta,
                "ingresos": _money(ingresos),
                "gastos": gasto,
                "balance": _money(_d(ingresos) - gasto),
            }
        )
    return filas


def flujo_caja(periodo: str = "mensual", fecha_inicio: date | None = None, fecha_fin: date | None = None) -> list[dict]:
    periodo = _periodo_normalizado(periodo)
    inicio, fin = _rango_por_periodo(periodo)
    inicio = fecha_inicio or inicio
    fin = fecha_fin or fin

    def agrupar(qs, campo="monto"):
        if inicio:
            qs = qs.filter(fecha__gte=inicio)
        if fin:
            qs = qs.filter(fecha__lte=fin)
        return {
            _etiqueta_periodo(f["periodo"], periodo): _d(f["total"])
            for f in qs.annotate(periodo=_trunc(periodo)).values("periodo").annotate(total=Sum(campo))
        }

    entradas = agrupar(Ingreso.objects.all())
    salidas_gastos = agrupar(Gasto.objects.all())
    salidas_compras = agrupar(ComprasMenores.objects.all())

    claves = set(entradas) | set(salidas_gastos) | set(salidas_compras)
    filas = []
    acumulado = CERO
    for clave in sorted(claves):
        entrada = entradas.get(clave, CERO)
        salida = salidas_gastos.get(clave, CERO) + salidas_compras.get(clave, CERO)
        neto = entrada - salida
        acumulado += neto
        filas.append(
            {
                "periodo": clave,
                "entradas": _money(entrada),
                "salidas": _money(salida),
                "neto": _money(neto),
                "saldo_acumulado": _money(acumulado),
            }
        )
    return filas


def saldo_real_caja() -> dict:
    ingresos = _d(Ingreso.objects.aggregate(t=Sum("monto"))["t"])
    gastos = _d(Gasto.objects.aggregate(t=Sum("monto"))["t"]) + _d(
        ComprasMenores.objects.aggregate(t=Sum("monto"))["t"]
    )
    return {
        "total_ingresos": _money(ingresos),
        "total_gastos": _money(gastos),
        "saldo_caja": _money(ingresos - gastos),
    }


def estadisticas_generales(filtros: FiltrosVenta | None = None) -> dict:
    """KPIs, ranking y distribuciones para el tablero de decisiones."""
    filtros = filtros or FiltrosVenta()
    ventas = ventas_filtradas(filtros)
    top = productos_mas_vendidos(filtros, limite=5)
    kpis = calcular_kpis(filtros)
    detalles = DetalleVenta.objects.filter(venta__in=ventas).aggregate(
        unidades=Coalesce(Sum("cantidad"), Value(0)),
        ingresos_detalle=Coalesce(Sum("subtotal"), Value(CERO, output_field=DecimalField(max_digits=14, decimal_places=2))),
    )
    por_estado = list(
        ventas.values("estado").annotate(cantidad=Count("id_venta"), total=Sum("total")).order_by("-cantidad")
    )
    for fila in por_estado:
        fila["estado_display"] = dict(Venta.ESTADOS).get(fila["estado"], fila["estado"])
        fila["total"] = _money(fila["total"])
    por_medio = list(
        ventas.values("medio_pago").annotate(cantidad=Count("id_venta"), total=Sum("total")).order_by("-total")
    )
    for fila in por_medio:
        fila["medio_display"] = dict(Venta.MEDIOS_PAGO).get(fila["medio_pago"], fila["medio_pago"])
        fila["total"] = _money(fila["total"])

    return {
        "kpis": kpis,
        "unidades_vendidas": detalles["unidades"] or 0,
        "postre_mas_popular": top[0] if top else None,
        "top_productos": top,
        "ventas_por_categoria": ventas_por_categoria(filtros),
        "ventas_por_estado": por_estado,
        "ventas_por_medio_pago": por_medio,
        "ventas_por_empleado": ventas_por_empleado(filtros),
        "gastos_por_categoria": gastos_por_categoria(filtros),
        "ventas_mensuales": ventas_por_periodo("mensual", filtros),
        "productos_sin_rotacion": productos_sin_rotacion(),
        "saldo_caja": saldo_real_caja(),
        "conteos": {
            "productos": Producto.objects.count(),
            "clientes": Cliente.objects.count(),
            "empleados": Empleado.objects.count(),
            "categorias": Categoria.objects.count(),
            "stock_bajo": Producto.objects.filter(stock__lte=F("stock_minimo")).count(),
            "por_vencer": Producto.objects.filter(
                fecha_caducidad__isnull=False,
                fecha_caducidad__gte=timezone.localdate(),
                fecha_caducidad__lte=timezone.localdate() + timedelta(days=3),
            ).count(),
        },
    }


def exportar_ventas_csv(filtros: FiltrosVenta | None = None) -> bytes:
    filas = ventas_detalladas(filtros)
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    writer.writerow(
        ["ID", "Fecha", "Cliente", "Empleado", "Estado", "Medio de pago", "Productos", "Cantidad", "Total"]
    )
    for f in filas:
        writer.writerow(
            [
                f["id_venta"],
                f["fecha"].strftime("%d-%m-%Y"),
                f["cliente"],
                f["empleado"],
                f["estado"],
                f["medio_pago"],
                f["productos"],
                f["cantidad"],
                f["total"],
            ]
        )
    # BOM para que Excel reconozca UTF-8.
    return "\ufeff".encode("utf-8") + buffer.getvalue().encode("utf-8")


def exportar_ventas_excel(filtros: FiltrosVenta | None = None) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    filas = ventas_detalladas(filtros)
    wb = Workbook()
    ws = wb.active
    ws.title = "Ventas"
    encabezados = ["ID", "Fecha", "Cliente", "Empleado", "Estado", "Medio de pago", "Productos", "Cantidad", "Total"]
    ws.append(encabezados)
    for celda in ws[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="7A3E1A")
    for f in filas:
        ws.append(
            [
                f["id_venta"],
                f["fecha"],
                f["cliente"],
                f["empleado"],
                f["estado"],
                f["medio_pago"],
                f["productos"],
                f["cantidad"],
                float(f["total"]),
            ]
        )
    ws.freeze_panes = "A2"
    for columna, ancho in {"A": 8, "B": 12, "C": 24, "D": 24, "E": 12, "F": 22, "G": 50, "H": 10, "I": 14}.items():
        ws.column_dimensions[columna].width = ancho
    salida = io.BytesIO()
    wb.save(salida)
    return salida.getvalue()
