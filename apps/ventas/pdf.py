"""Generación de comprobantes de pedido en PDF con ReportLab.

El módulo es independiente de la vista/API: devuelve los bytes del PDF para
que el adaptador (HTTP Response, email, archivo, etc.) decida qué hacer.
"""
from __future__ import annotations

from io import BytesIO

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A5
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from apps.ventas.models import Venta

NOMBRE_NEGOCIO = "Postres Mariangel"
MONEDA = "COP"
MARGEN = 14 * mm
ANCHO_CONTENIDO = A5[0] - 2 * MARGEN  # ≈ 120 mm
COLOR_PRIMARIO = colors.HexColor("#5b2c6f")
COLOR_CLARO = colors.HexColor("#f6f0f8")
COLOR_TEXTO = colors.HexColor("#3d2b1f")
COLOR_MUTED = colors.HexColor("#666666")


def _estilos():
    base = getSampleStyleSheet()
    return {
        "titulo": ParagraphStyle(
            "TituloComprobante",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=16,
            leading=19,
            alignment=TA_CENTER,
            spaceAfter=3,
            textColor=COLOR_PRIMARIO,
        ),
        "subtitulo": ParagraphStyle(
            "SubtituloComprobante",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            leading=11,
            alignment=TA_CENTER,
            textColor=COLOR_MUTED,
        ),
        "celda": ParagraphStyle(
            "CeldaComprobante",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            leading=10.5,
            textColor=COLOR_TEXTO,
        ),
        "celda_derecha": ParagraphStyle(
            "CeldaDerechaComprobante",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            leading=10.5,
            alignment=TA_RIGHT,
            textColor=COLOR_TEXTO,
        ),
        "total": ParagraphStyle(
            "TotalComprobante",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=11,
            leading=13,
            alignment=TA_RIGHT,
            textColor=COLOR_PRIMARIO,
        ),
        "nota": ParagraphStyle(
            "NotaComprobante",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=7.5,
            leading=10,
            textColor=COLOR_MUTED,
        ),
    }


def _fmt(valor) -> str:
    return f"$ {valor:,.0f}"


def _pie(canvas, doc):
    """Línea y numeración de página con márgenes idénticos al cuerpo."""
    canvas.saveState()
    canvas.setStrokeColor(COLOR_PRIMARIO)
    canvas.setLineWidth(0.6)
    canvas.line(MARGEN, 12 * mm, A5[0] - MARGEN, 12 * mm)
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(COLOR_MUTED)
    canvas.drawString(MARGEN, 8 * mm, f"{NOMBRE_NEGOCIO} · Comprobante de pedido")
    canvas.drawRightString(A5[0] - MARGEN, 8 * mm, f"Página {doc.page}")
    canvas.restoreState()


def generar_comprobante_pdf(venta: Venta) -> bytes:
    """Devuelve el PDF del comprobante de una venta como bytes."""
    venta = Venta.objects.select_related("empleado__usuario", "cliente__usuario").prefetch_related(
        "detalles__producto"
    ).get(pk=venta.pk)

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A5,
        rightMargin=MARGEN,
        leftMargin=MARGEN,
        topMargin=MARGEN,
        bottomMargin=18 * mm,
        title=f"Comprobante de pedido #{venta.id_venta}",
        author=NOMBRE_NEGOCIO,
    )
    estilos = _estilos()
    historia = []

    # Encabezado centrado y regla de separación.
    historia.append(Paragraph(NOMBRE_NEGOCIO, estilos["titulo"]))
    historia.append(
        Paragraph(
            f"Comprobante de pedido · {MONEDA} · Emitido {timezone.localdate():%d/%m/%Y}",
            estilos["subtitulo"],
        )
    )
    historia.append(HRFlowable(width="100%", thickness=1, color=COLOR_PRIMARIO))
    historia.append(Spacer(1, 8))

    # Datos del pedido en dos columnas etiqueta/valor (ancho total = 120 mm).
    empleado = venta.empleado.usuario.nombre if venta.empleado and venta.empleado.usuario else "—"
    datos = [
        [Paragraph("Pedido N°", estilos["celda"]), str(venta.id_venta),
         Paragraph("Fecha", estilos["celda"]), f"{venta.fecha:%d/%m/%Y}"],
        [Paragraph("Cliente", estilos["celda"]),
         Paragraph(venta.nombre_cliente, estilos["celda"]),
         Paragraph("Empleado", estilos["celda"]),
         Paragraph(empleado, estilos["celda"])],
        [Paragraph("Medio de pago", estilos["celda"]),
         Paragraph(venta.get_medio_pago_display(), estilos["celda"]),
         Paragraph("Estado", estilos["celda"]),
         Paragraph(venta.get_estado_display(), estilos["celda"])],
    ]
    tabla_datos = Table(datos, colWidths=[26 * mm, 36 * mm, 22 * mm, 36 * mm], hAlign="LEFT")
    tabla_datos.setStyle(
        TableStyle(
            [
                ("FONTNAME", (1, 0), (1, -1), "Helvetica-Bold"),
                ("FONTNAME", (3, 0), (3, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("TEXTCOLOR", (1, 0), (1, -1), COLOR_PRIMARIO),
                ("TEXTCOLOR", (3, 0), (3, -1), COLOR_PRIMARIO),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LINEBELOW", (0, -1), (-1, -1), 0.5, colors.HexColor("#e8d8c8")),
            ]
        )
    )
    historia.append(tabla_datos)
    historia.append(Spacer(1, 12))

    # Detalle de productos: nombres largos se ajustan, importes alineados a la derecha.
    filas = [[
        Paragraph(f'<font color="white"><b>{texto}</b></font>', estilos["celda"])
        for texto in ("Producto", "Cant.", "P. unitario", "Subtotal")
    ]]
    for detalle in venta.detalles.all():
        filas.append([
            Paragraph(detalle.producto.descripcion, estilos["celda"]),
            str(detalle.cantidad),
            Paragraph(_fmt(detalle.precio_unitario), estilos["celda_derecha"]),
            Paragraph(_fmt(detalle.subtotal), estilos["celda_derecha"]),
        ])

    tabla_items = Table(
        filas,
        colWidths=[50 * mm, 14 * mm, 28 * mm, 28 * mm],
        repeatRows=1,
        hAlign="LEFT",
    )
    tabla_items.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), COLOR_PRIMARIO),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, COLOR_CLARO]),
                ("LINEBELOW", (0, -1), (-1, -1), 0.8, COLOR_PRIMARIO),
            ]
        )
    )
    historia.append(tabla_items)
    historia.append(Spacer(1, 10))

    tabla_total = Table(
        [["Total del pedido", Paragraph(_fmt(venta.total), estilos["total"])]],
        colWidths=[84 * mm, 36 * mm],
        hAlign="LEFT",
    )
    tabla_total.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (0, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (0, 0), 11),
                ("TEXTCOLOR", (0, 0), (0, 0), COLOR_PRIMARIO),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("LINEABOVE", (0, 0), (-1, 0), 1, COLOR_PRIMARIO),
            ]
        )
    )
    historia.append(tabla_total)
    historia.append(Spacer(1, 12))
    historia.append(
        Paragraph(
            "Gracias por elegirnos. Este comprobante es un resumen del pedido; "
            "no equivale a una factura tributaria.",
            estilos["nota"],
        )
    )

    doc.build(historia, onFirstPage=_pie, onLaterPages=_pie)
    return buffer.getvalue()


def nombre_archivo(venta: Venta) -> str:
    return f"comprobante_pedido_{venta.id_venta}.pdf"
