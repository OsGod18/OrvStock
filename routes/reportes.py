import io
import os
import time
from datetime import datetime
from xml.sax.saxutils import escape
from flask import Blueprint, send_file, render_template
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, HRFlowable
from database import get_db_connection

reportes_bp = Blueprint("reportes", __name__, url_prefix="/reportes")

# ============================================================
# PÁGINA PRINCIPAL DE REPORTES
# ============================================================

@reportes_bp.route("/")
def reportes():

    conn = get_db_connection()
    cursor = conn.cursor()

    # Inversión total
    cursor.execute("""
        SELECT
        COALESCE(SUM(precio_producto * stock),0) AS inversion
        FROM productos
        WHERE activo=TRUE
    """)
    inversion = cursor.fetchone()["inversion"]

    # Ganancia total
   
    cursor.execute("""
    SELECT
        COALESCE(ventas.ganancia_total,0)
        -
        COALESCE(perdidas.total_perdidas,0)
    AS ganancia

    FROM
    (
        SELECT
            SUM(
                (p.ganancia + p.precio_envio)
                * dv.cantidad_vendida
            ) AS ganancia_total
        FROM detalle_ventas dv
        INNER JOIN productos p
            ON dv.id_producto = p.id_producto
    ) ventas

    CROSS JOIN

    (
        SELECT
            SUM(costo_perdida) AS total_perdidas
        FROM historial_movimientos
        WHERE tipo_movimiento='PERDIDA'
    ) perdidas
    """)

    ganancia = cursor.fetchone()["ganancia"]

    # Total clientes
    cursor.execute("""
        SELECT COUNT(*) AS clientes
        FROM clientes
    """)
    clientes = cursor.fetchone()["clientes"]

    # Total ventas
    cursor.execute("""
        SELECT COUNT(*) AS ventas
        FROM ventas
    """)
    ventas = cursor.fetchone()["ventas"]

    

    kpis = { "inversion": "${:,.0f}".format(inversion), "ganancia": "${:,.0f}".format(ganancia), "clientes": clientes, "ventas": ventas }

    #DASHBOARD VENTAS POR MARCA
    cursor.execute("""
    SELECT
    p.marca,
    SUM(dv.cantidad_vendida) AS cantidad
    FROM detalle_ventas dv
    INNER JOIN productos p
    ON dv.id_producto=p.id_producto
    GROUP BY p.marca
    ORDER BY cantidad ASC
    """)

    datos=cursor.fetchall()

    marcas = [fila["marca"] for fila in datos]
    ventas_marca = [float(fila["cantidad"]) for fila in datos]

    #DASHBOARD PRODUCTOS CON MAYOR STOCK
    cursor.execute("""
    SELECT nombre, stock
    FROM productos
    WHERE activo=TRUE
    ORDER BY stock ASC
    LIMIT 8
    """)

    datos=cursor.fetchall()

    nombres_stock = [fila["nombre"] for fila in datos]
    stock_productos = [int(fila["stock"]) for fila in datos]

    #PRODUCTOS MAS VENDIDOS
    cursor.execute("""
    SELECT
    p.nombre,
    SUM(dv.cantidad_vendida) AS cantidad
    FROM detalle_ventas dv
    INNER JOIN productos p
    ON dv.id_producto=p.id_producto
    GROUP BY p.nombre
    ORDER BY cantidad DESC
    LIMIT 4
    """)

    datos=cursor.fetchall()

    nombres_vendidos=[fila["nombre"] for fila in datos]
    cantidad_vendida=[int(fila["cantidad"]) for fila in datos]

    cursor.execute("""
    SELECT
    MONTH(fecha_venta) AS numero_mes,
    COALESCE(SUM(total_venta),0) AS total
    FROM ventas
    WHERE MONTH(fecha_venta) BETWEEN 6 AND 12
    GROUP BY numero_mes
    ORDER BY numero_mes
    """)

    datos=cursor.fetchall()

    mapa={ 6:0, 7:0, 8:0, 9:0, 10:0, 11:0, 12:0 }

    for fila in datos:
        mapa[fila["numero_mes"]]=float(fila["total"])

    meses=[ "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic" ]

    ventas_mes=[ mapa[6], mapa[7], mapa[8], mapa[9], mapa[10], mapa[11], mapa[12] ]

    cursor.close()
    conn.close()

    return render_template( "reportes.html", kpis=kpis, marcas=marcas, ventas_marca=ventas_marca, nombres_stock=nombres_stock, stock_productos=stock_productos, nombres_vendidos=nombres_vendidos, cantidad_vendida=cantidad_vendida, meses=meses, ventas_mes=ventas_mes)

# =====================================================
# COLORES ORVEX
# =====================================================
COLOR_MORADO = colors.HexColor("#19082B")
COLOR_LAVANDA = colors.HexColor("#9B8EAF")
COLOR_DORADO = colors.HexColor("#9A7B00")
COLOR_FONDO = colors.HexColor("#F7F5FB")
COLOR_TEXTO = colors.HexColor("#333333")

# =====================================================
# ESTILOS
# =====================================================
ESTILOS = getSampleStyleSheet()

ESTILO_MARCA = ParagraphStyle(
    "marca",
    parent=ESTILOS["Title"],
    fontName="Times-Bold",
    fontSize=28,
    alignment=TA_CENTER,
    textColor=colors.HexColor("#FFD700"),
    spaceAfter=2
)

ESTILO_SUBTITULO = ParagraphStyle(
    "subtitulo",
    parent=ESTILOS["Normal"],
    fontName="Times-Italic",
    fontSize=11,
    alignment=TA_CENTER,
    textColor=colors.white
)

ESTILO_TITULO = ParagraphStyle(
    "titulo",
    parent=ESTILOS["Heading1"],
    fontName="Helvetica-Bold",
    fontSize=14,
    textColor=COLOR_MORADO
)

ESTILO_NORMAL = ParagraphStyle(
    "normal",
    parent=ESTILOS["Normal"],
    fontName="Helvetica",
    fontSize=10,
    textColor=COLOR_TEXTO
)

ESTILO_NORMAL_D = ParagraphStyle(
    "normal_d",
    parent=ESTILO_NORMAL,
    alignment=TA_RIGHT
)

ESTILO_HEADER = ParagraphStyle(
    "header",
    parent=ESTILOS["Normal"],
    fontName="Helvetica-Bold",
    fontSize=9,
    alignment=TA_CENTER,
    textColor=colors.white
)

ESTILO_CELDA = ParagraphStyle(
    "celda",
    parent=ESTILOS["Normal"],
    fontName="Helvetica",
    fontSize=9,
    alignment=TA_CENTER,
    textColor=COLOR_TEXTO
)

ESTILO_TOTAL = ParagraphStyle(
    "total",
    parent=ESTILOS["Normal"],
    fontName="Helvetica-Bold",
    fontSize=12,
    alignment=TA_RIGHT,
    textColor=COLOR_DORADO
)

# =====================================================
# ENCABEZADO Y AUXILIARES (Refactorizados/Corregidos)
# =====================================================
def agregar_encabezado(doc, elementos, titulo):
    encabezado = Table([
        [Paragraph("ORVEX", ESTILO_MARCA)],
        [Paragraph("Perfumería de Jessica De la Peña — " + titulo, ESTILO_SUBTITULO)]
    ], colWidths=[doc.width])
    encabezado.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), COLOR_MORADO),
        ("TOPPADDING", (0, 0), (-1, 0), 14),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 14)
    ]))
    elementos.append(encabezado)
    elementos.append(Spacer(1, 0.6 * cm))

def agregar_info(doc, elementos, titulo):
    fecha = datetime.now().strftime("%d/%m/%Y - %I:%M %p")
    tabla = Table([
        [Paragraph(titulo, ESTILO_TITULO), Paragraph("Generado: " + fecha, ESTILO_NORMAL_D)]
    ], colWidths=[doc.width / 2, doc.width / 2])
    tabla.setStyle(TableStyle([
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE")
    ]))
    elementos.append(tabla)
    elementos.append(Spacer(1, 0.2 * cm))
    elementos.append(HRFlowable(width="100%", color=COLOR_LAVANDA, thickness=1))
    elementos.append(Spacer(1, 0.5 * cm))

def agregar_tabla(elementos, encabezados, filas, anchos):
    datos = [[Paragraph(escape(str(col)), ESTILO_HEADER) for col in encabezados]]
    for fila in filas:
        datos.append([Paragraph(escape(str(valor)), ESTILO_CELDA) for valor in fila])
    
    tabla = Table(datos, colWidths=anchos, repeatRows=1)
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), COLOR_MORADO),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, COLOR_FONDO]),
        ("LINEBELOW", (0, 0), (-1, -1), 0.3, COLOR_LAVANDA),
        ("GRID", (0, 0), (-1, -1), 0.2, COLOR_LAVANDA),
        ("ALIGN", (0, 0), (-1, -1), "CENTER")
    ]))
    elementos.append(tabla)

def agregar_pie(elementos):
    elementos.append(Spacer(1, 0.9 * cm))
    elementos.append(HRFlowable(width="60%", color=colors.HexColor("#FFD700"), thickness=0.8, hAlign="CENTER"))
    elementos.append(Spacer(1, 0.4 * cm))
    elementos.append(Paragraph("Reporte generado automáticamente por ORVSTOCK", ParagraphStyle("pie", parent=ESTILO_NORMAL, alignment=TA_CENTER, textColor=COLOR_MORADO, fontName="Times-Italic")))
    elementos.append(Paragraph("Jessica De la Peña — CEO ORVEX", ParagraphStyle("firma", parent=ESTILO_NORMAL, alignment=TA_CENTER, textColor=COLOR_DORADO, fontName="Times-Bold")))



def _crear_encabezado(titulo):
    elementos = []
    encabezado = Table([[Paragraph("ORVEX", ESTILO_MARCA)], [Paragraph("Perfumería de Jessica De la Peña — " + titulo, ESTILO_SUBTITULO)]], colWidths=[450])
    encabezado.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), COLOR_MORADO),
        ("TOPPADDING", (0, 0), (-1, 0), 14),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 14),
        ("ALIGN", (0, 0), (-1, -1), "CENTER")
    ]))
    elementos.append(encabezado)
    elementos.append(Spacer(1, 0.4 * cm))
    
    fecha = datetime.now().strftime("%d/%m/%Y - %I:%M %p")
    tabla_info = Table([[Paragraph(titulo, ESTILO_TITULO), Paragraph("Generado: " + fecha, ESTILO_NORMAL_D)]], colWidths=[225, 225])
    tabla_info.setStyle(TableStyle([("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    elementos.append(tabla_info)
    elementos.append(HRFlowable(width="100%", color=COLOR_LAVANDA, thickness=1))
    elementos.append(Spacer(1, 0.4 * cm))
    return elementos

def _crear_tabla(filas, anchos):
    datos = []
    datos.append([Paragraph(escape(str(col)), ESTILO_HEADER) for col in filas[0]])
    for fila in filas[1:]:
        datos.append([Paragraph(escape(str(valor)), ESTILO_CELDA) for valor in fila])
    
    tabla = Table(datos, colWidths=anchos, repeatRows=1)
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), COLOR_MORADO),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, COLOR_FONDO]),
        ("LINEBELOW", (0, 0), (-1, -1), 0.3, COLOR_LAVANDA),
        ("GRID", (0, 0), (-1, -1), 0.2, COLOR_LAVANDA),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE")
    ]))
    return tabla

def _crear_footer():
    elementos = []
    elementos.append(Spacer(1, 0.6 * cm))
    elementos.append(HRFlowable(width="60%", color=colors.HexColor("#FFD700"), thickness=0.8, hAlign="CENTER"))
    elementos.append(Spacer(1, 0.3 * cm))
    elementos.append(Paragraph("Reporte generado automáticamente por ORVSTOCK", ParagraphStyle("pie", parent=ESTILO_NORMAL, alignment=TA_CENTER, textColor=COLOR_MORADO, fontName="Times-Italic")))
    elementos.append(Paragraph("Jessica De la Peña — CEO ORVEX", ParagraphStyle("firma", parent=ESTILO_NORMAL, alignment=TA_CENTER, textColor=COLOR_DORADO, fontName="Times-Bold")))
    return elementos

# ============================================================
# REPORTE PDF - CLIENTES
# ============================================================
@reportes_bp.route("/clientes/pdf")
def pdf_clientes():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id_cliente, nombre_completo, cc, telefono, correo
        FROM clientes
        ORDER BY nombre_completo
    """)

    
    clientes = cursor.fetchall()
    cursor.close()
    conn.close()

    buffer = io.BytesIO()

    doc = SimpleDocTemplate( buffer, pagesize=letter, topMargin=1.5*cm, bottomMargin=1.5*cm, leftMargin=2*cm, rightMargin=2*cm )
    elementos = []
    
    elementos.extend(_crear_encabezado("REPORTE DE CLIENTES"))
    elementos.append(Paragraph("Listado actual de clientes registrados en OrvStock.", ESTILO_NORMAL))
    elementos.append(Spacer(1, 0.4 * cm))

    filas = [["ID", "Nombre", "Documento", "Teléfono", "Correo"]]
    for c in clientes:
        filas.append([
            str(c["id_cliente"]),
            c["nombre_completo"],
            c["cc"],
            c["telefono"] or "-",
            c["correo"] or "-"
        ])

    tabla = _crear_tabla(filas, [1.2 * cm, 5 * cm, 3.2 * cm, 3.2 * cm, 5.4 * cm])
    elementos.append(tabla)
    elementos.append(Spacer(1, 0.8 * cm))
    elementos.extend(_crear_footer())
    
    doc.build(elementos)

    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name="Clientes_OrvStock.pdf",
        mimetype="application/pdf"
    )

# ============================================================
# REPORTE PDF - PRODUCTOS
# ============================================================
@reportes_bp.route("/productos/pdf")
def pdf_productos():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id_producto, nombre, marca, precio_producto, precio_envio, ganancia, precio_total, stock
        FROM productos
        WHERE activo=TRUE
        ORDER BY nombre
    """)
    productos = cursor.fetchall()
    cursor.close()
    conn.close()

    buffer = io.BytesIO()

    doc = SimpleDocTemplate( buffer, pagesize=letter, topMargin=1.5*cm, bottomMargin=1.5*cm, leftMargin=2*cm, rightMargin=2*cm )
    elementos = []

    elementos.extend(_crear_encabezado("REPORTE DE PRODUCTOS"))
    elementos.append(Paragraph("Listado actual del inventario registrado.", ESTILO_NORMAL))
    elementos.append(Spacer(1, 0.4 * cm))

    filas = [["ID", "Producto", "Marca", "Costo", "Envío", "Ganancia", "Venta", "Stock"]]
    for p in productos:
        filas.append([
            str(p["id_producto"]),
            p["nombre"],
            p["marca"],
            "$ {:,.0f}".format(p["precio_producto"]),
            "$ {:,.0f}".format(p["precio_envio"]),
            "$ {:,.0f}".format(p["ganancia"]),
            "$ {:,.0f}".format(p["precio_total"]),
            str(p["stock"])
        ])

    tabla = _crear_tabla(
    filas,
    [
        1 * cm,    # ID
        3.8 * cm,  # Producto
        2.3 * cm,  # Marca
        2.1 * cm,  # Costo
        2.1 * cm,  # Envío
        2.1 * cm,  # Ganancia
        2.1 * cm,  # Venta
        1.4 * cm   # Stock
    ]
)
    elementos.append(tabla)
    elementos.append(Spacer(1, 0.8 * cm))
    elementos.extend(_crear_footer())

    doc.build(elementos)

    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name="Productos_OrvStock.pdf",
        mimetype="application/pdf"
    )

# ============================================================
# REPORTE PDF - FACTURAS
# ============================================================
@reportes_bp.route("/facturas/pdf")
def pdf_facturas():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id_factura, id_venta, ruta_pdf, fecha_generacion
        FROM facturas
        ORDER BY id_factura ASC
    """)
    facturas = cursor.fetchall()
    cursor.close()
    conn.close()

    buffer = io.BytesIO()

    doc = SimpleDocTemplate( buffer, pagesize=letter, topMargin=1.5*cm, bottomMargin=1.5*cm, leftMargin=2*cm, rightMargin=2*cm )
    elementos = []

    elementos.extend(_crear_encabezado("REPORTE DE FACTURAS"))
    elementos.append(Paragraph("Facturas generadas por el sistema OrvStock.", ESTILO_NORMAL))
    elementos.append(Spacer(1, 0.4 * cm))

    filas = [["Factura", "Venta", "Fecha", "Archivo PDF"]]
    for factura in facturas:
        filas.append([
            str(factura["id_factura"]),
            str(factura["id_venta"]),
            factura["fecha_generacion"].strftime("%d/%m/%Y %I:%M %p"),
            factura["ruta_pdf"]
        ])

    tabla = _crear_tabla(filas, [2 * cm, 2 * cm, 5 * cm, 8 * cm])
    elementos.append(tabla)
    elementos.append(Spacer(1, 0.8 * cm))
    elementos.extend(_crear_footer())

    doc.build(elementos)

    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name="Facturas_OrvStock.pdf",
        mimetype="application/pdf"
    )

# ============================================================
# REPORTE PDF - VENTAS
# ============================================================
@reportes_bp.route("/ventas/pdf")
def pdf_ventas():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT ventas.id_venta, clientes.nombre_completo, clientes.cc, ventas.fecha_venta, ventas.total_venta, ventas.porcentaje_descuento, ventas.valor_descuento
        FROM ventas
        INNER JOIN clientes ON ventas.id_cliente=clientes.id_cliente
        ORDER BY ventas.id_venta ASC
    """)
    ventas = cursor.fetchall()
    cursor.close()
    conn.close()

    buffer = io.BytesIO()

    doc = SimpleDocTemplate( buffer, pagesize=letter, topMargin=1.5*cm, bottomMargin=1.5*cm, leftMargin=2*cm, rightMargin=2*cm )
    elementos = []

    elementos.extend(_crear_encabezado("REPORTE DE VENTAS"))
    elementos.append(Paragraph("Historial completo de ventas registradas.", ESTILO_NORMAL))
    elementos.append(Spacer(1, 0.4 * cm))

    filas = [["Venta", "Cliente", "Documento", "Fecha", "Total", "Desc %", "Valor Desc", "Total"]]
    total_general = 0
    for venta in ventas:
        total_general += venta["total_venta"]
        filas.append([
    str(venta["id_venta"]),
    venta["nombre_completo"],
    venta["cc"],
    venta["fecha_venta"].strftime("%d/%m/%Y"),
    "$ {:,.0f}".format(venta["total_venta"] + venta["valor_descuento"]),
    f"{venta['porcentaje_descuento']}%",
    "$ {:,.0f}".format(venta["valor_descuento"]),
    "$ {:,.0f}".format(venta["total_venta"])
])

    tabla = _crear_tabla(
    filas,
    [
        1.5 * cm,  # venta
        4.5 * cm,  # cliente
        3.0 * cm,  # documento
        2.5 * cm,  # fecha
        2.5 * cm,  # subtotal
        1.5 * cm,  # descuento
        2.5 * cm,  # valor desc
        2.5 * cm   # total
    ])
    elementos.append(tabla)
    elementos.append(Spacer(1, 0.7 * cm))
    elementos.append(Paragraph("<b>TOTAL VENDIDO:</b> $ {:,.0f}".format(total_general), ESTILO_TOTAL))
    elementos.append(Spacer(1, 0.7 * cm))
    elementos.extend(_crear_footer())

    doc.build(elementos)

    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name="Ventas_OrvStock.pdf",
        mimetype="application/pdf"
    )


