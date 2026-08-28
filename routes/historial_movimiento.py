from flask import ( Blueprint, render_template, request, redirect, url_for, flash, send_file)
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import cm
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, HRFlowable
import os
from datetime import datetime
import pymysql

historial_bp = Blueprint("historial", __name__, template_folder="../templates")

# -------------------------------
# CONEXION A MYSQL
# -------------------------------
def conectar():
    return pymysql.connect(
        host="localhost",
        user="root",
        password="omarstiven123",
        database="orvex_db",
        cursorclass=pymysql.cursors.DictCursor
    )

# -------------------------------
# VACIAR HISTORIAL
# -------------------------------
def historial_vacio(cursor):
    cursor.execute("SELECT COUNT(*) total FROM historial_movimientos")
    return cursor.fetchone()["total"] == 0

# ---------------------------------------
# MARCAR VENTA COMO PÉRDIDA
# ---------------------------------------
@historial_bp.route("/marcar_perdida", methods=["POST"])
def marcar_perdida():

    conexion = conectar()
    cursor = conexion.cursor()

    id_movimiento = request.form.get("id_movimiento")
    motivo = request.form.get("motivo", "").strip()
    aplica_reposicion = request.form.get("reposicion") == "true"

    # Buscar el movimiento vendido junto con el costo real del producto
    cursor.execute("""
        SELECT *
        FROM historial_movimientos
        WHERE id=%s
        AND tipo_movimiento='VENDIDO'
    """, (id_movimiento,))

    movimiento = cursor.fetchone()

    if movimiento is None:
        conexion.close()
        flash("Movimiento no encontrado.", "error")
        return redirect(url_for("historial.historial"))

    costo_real = movimiento["costo_producto"]

    costo_perdida = costo_real * movimiento["cantidad"]

    # Registrar nueva pérdida
    cursor.execute("""
        INSERT INTO historial_movimientos(
            tipo_movimiento,
            id_producto,
            id_venta,
            nombre_producto,
            marca_producto,
            imagen_presentacion,
            precio_total,
            cantidad,
            cliente,
            razon_perdida,
            aplica_reposicion,
            costo_perdida
        )
        VALUES(
            'PERDIDA',
            %s,%s,%s,%s,%s,%s,%s,%s,
            %s,%s,%s
        )
    """, (
        movimiento["id_producto"],
        movimiento["id_venta"],
        movimiento["nombre_producto"],
        movimiento["marca_producto"],
        movimiento["imagen_presentacion"],
        movimiento["precio_total"],
        movimiento["cantidad"],
        movimiento["cliente"],
        motivo,
        aplica_reposicion,
        costo_perdida
    ))

    conexion.commit()
    conexion.close()

    flash("Venta marcada como pérdida.", "success")

    return redirect(url_for("historial.historial"))

# -------------------------------
# HISTORIAL
# -------------------------------
@historial_bp.route("/historial")
def historial():
    conexion = conectar()
    cursor = conexion.cursor()
    busqueda = request.args.get("q", "").strip()

    # KPIs
    cursor.execute("SELECT COUNT(*) total FROM historial_movimientos WHERE tipo_movimiento='VENDIDO'")
    vendidos = cursor.fetchone()["total"]
    cursor.execute("SELECT COUNT(*) total FROM historial_movimientos WHERE tipo_movimiento='SURTIDO'")
    surtidos = cursor.fetchone()["total"]
    cursor.execute("SELECT COUNT(*) total FROM historial_movimientos WHERE tipo_movimiento='AGREGADO'")
    agregados = cursor.fetchone()["total"]
    cursor.execute("SELECT COUNT(*) total FROM historial_movimientos WHERE tipo_movimiento='ELIMINADO'")
    eliminados = cursor.fetchone()["total"]
    cursor.execute("""SELECT COUNT(*) AS cantidad_perdidas, COALESCE(SUM(costo_perdida),0) AS total_perdidas FROM historial_movimientos WHERE tipo_movimiento='PERDIDA' """)
    datos_perdidas = cursor.fetchone()
    cantidad_perdidas = datos_perdidas["cantidad_perdidas"]
    total_perdidas = datos_perdidas["total_perdidas"]

    # CONSULTA PRINCIPAL
    consulta = "SELECT * FROM historial_movimientos"
    parametros = []

    if busqueda != "":
        consulta += """
        WHERE LPAD(id_producto,5,'0') LIKE %s
        OR tipo_movimiento LIKE %s
        OR nombre_producto LIKE %s
        OR marca_producto LIKE %s
        OR cliente LIKE %s
        """
        texto = "%" + busqueda + "%"
        parametros = [texto, texto, texto, texto, texto]

    consulta += " ORDER BY fecha_movimiento DESC"
    cursor.execute(consulta, parametros)
    movimientos = cursor.fetchall()
    conexion.close()
    
    return render_template(
        "historial-movimiento.html", 
        movimientos=movimientos, 
        vendidos=vendidos, 
        surtidos=surtidos,
        agregados=agregados, 
        eliminados=eliminados, 
        busqueda=busqueda,
        cantidad_perdidas=cantidad_perdidas,
        total_perdidas=total_perdidas
    )

@historial_bp.route("/vaciar_historial", methods=["POST"])
def vaciar_historial():
    conexion = conectar()
    cursor = conexion.cursor()

    if historial_vacio(cursor):
        conexion.close()
        flash("Historial vacío", "historial_vacio")
        return redirect(url_for("historial.historial"))

    cursor.execute("TRUNCATE TABLE historial_movimientos")
    conexion.commit()
    conexion.close()
    flash("Historial limpiado exitosamente ✓", "historial_limpiado")
    
    return redirect(url_for("historial.historial"))

@historial_bp.route("/descargar_pdf")
def descargar_pdf():
    conexion = conectar()
    cursor = conexion.cursor()

    if historial_vacio(cursor):
        conexion.close()
        flash("Historial vacío", "historial_vacio")
        return redirect(url_for("historial.historial"))

    cursor.execute("SELECT * FROM historial_movimientos ORDER BY fecha_movimiento DESC")
    movimientos = cursor.fetchall()
    cursor.execute("SELECT COUNT(*) total FROM historial_movimientos WHERE tipo_movimiento='VENDIDO'")
    vendidos = cursor.fetchone()["total"]
    cursor.execute("SELECT COUNT(*) total FROM historial_movimientos WHERE tipo_movimiento='SURTIDO'")
    surtidos = cursor.fetchone()["total"]
    cursor.execute("SELECT COUNT(*) total FROM historial_movimientos WHERE tipo_movimiento='AGREGADO'")
    agregados = cursor.fetchone()["total"]
    cursor.execute("SELECT COUNT(*) total FROM historial_movimientos WHERE tipo_movimiento='ELIMINADO'")
    eliminados = cursor.fetchone()["total"]
    cursor.execute("""SELECT COUNT(*) AS cantidad_perdidas, COALESCE(SUM(costo_perdida),0) AS total_perdidas FROM historial_movimientos WHERE tipo_movimiento='PERDIDA'""")
    datos_perdidas = cursor.fetchone()
    cantidad_perdidas = datos_perdidas["cantidad_perdidas"]
    total_perdidas = datos_perdidas["total_perdidas"]
    conexion.close()

    carpeta = os.path.join(os.path.dirname(__file__), "static", "reportes")
    os.makedirs(carpeta, exist_ok=True)
    nombre = "Reporte_Historial.pdf"
    ruta = os.path.join(carpeta, nombre)

    _generar_pdf_historial(ruta, movimientos, vendidos, surtidos, agregados, eliminados, cantidad_perdidas, total_perdidas, datetime.now())

    return send_file(ruta, as_attachment=True, download_name=nombre, mimetype="application/pdf")

COLOR_MORADO = colors.HexColor("#19082B")
COLOR_LAVANDA = colors.HexColor("#9B8EAF")
COLOR_DORADO = colors.HexColor("#9A7B00")
COLOR_FONDO = colors.HexColor("#F7F5FB")
COLOR_TEXTO = colors.HexColor("#333333")

def _generar_pdf_historial(ruta, movimientos, vendidos, surtidos, agregados, eliminados, cantidad_perdidas, total_perdidas, fecha):
    doc = SimpleDocTemplate(
        ruta, 
        pagesize=letter, 
        topMargin=1.5*cm, 
        bottomMargin=1.5*cm, 
        leftMargin=1.5*cm, 
        rightMargin=1.5*cm
    )
    estilos = getSampleStyleSheet()
    elementos = []

    # ENCABEZADO
    estilo_logo = ParagraphStyle("logo", parent=estilos["Title"], fontName="Times-Bold", fontSize=28, textColor=colors.HexColor("#FFD700"), alignment=TA_CENTER)
    estilo_sub = ParagraphStyle("sub", parent=estilos["Normal"], fontName="Times-Italic", fontSize=11, textColor=colors.white, alignment=TA_CENTER)
    encabezado = Table([[Paragraph("ORVEX", estilo_logo)], [Paragraph("Reporte del Historial de Movimientos", estilo_sub)]], colWidths=[doc.width])
    encabezado.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), COLOR_MORADO), ("TOPPADDING", (0, 0), (-1, 0), 12), ("BOTTOMPADDING", (0, -1), (-1, -1), 12)]))
    
    elementos.append(encabezado)
    elementos.append(Spacer(1, .5*cm))

    # FECHA
    estilo_fecha = ParagraphStyle("fecha", parent=estilos["Normal"], fontName="Helvetica-Bold", fontSize=10, alignment=TA_RIGHT, textColor=COLOR_MORADO)
    elementos.append(Paragraph(fecha.strftime("Generado el %d/%m/%Y a las %I:%M %p"), estilo_fecha))
    elementos.append(Spacer(1, .2*cm))
    elementos.append(HRFlowable(width="100%", thickness=1, color=COLOR_LAVANDA))
    elementos.append(Spacer(1, .4*cm))

    # KPIs
    estiloTitulo = ParagraphStyle("t", parent=estilos["Heading2"], textColor=COLOR_MORADO)
    elementos.append(Paragraph("RESUMEN GENERAL", estiloTitulo))
    elementos.append(Spacer(1, .15*cm))
    tablaKPI = Table([["Vendidos", "Surtidos", "Agregados", "Pérdidas", "Eliminados"], [str(vendidos), str(surtidos), str(agregados), str(cantidad_perdidas), str(eliminados)]], colWidths=[doc.width/5]*5)
    tablaKPI.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), COLOR_MORADO), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("BACKGROUND", (0, 1), (-1, 1), COLOR_FONDO),
        ("GRID", (0, 0), (-1, -1), 0.5, COLOR_LAVANDA), ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)
    ]))
    elementos.append(tablaKPI)
    elementos.append(Spacer(1, .6*cm))

    # TABLA
    elementos.append(Paragraph("MOVIMIENTOS REGISTRADOS", estiloTitulo))
    elementos.append(Spacer(1, .2*cm))
    datos = [["ID", "Movimiento", "Producto", "Marca", "Cantidad", "Cliente", "Fecha"]]
    for m in movimientos:
        datos.append([
            "{:05d}".format(m["id_producto"]),
            m["tipo_movimiento"],
            m["nombre_producto"],
            m["marca_producto"],
            str(m["cantidad"]),
            m["cliente"] or "-",
            m["fecha_movimiento"].strftime("%d/%m/%Y")
        ])
    tabla = Table(datos, colWidths=[1.5*cm, 2.8*cm, 4.3*cm, 2.7*cm, 1.3*cm, 4.4*cm, 2.6*cm])
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), COLOR_MORADO), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("GRID", (0, 0), (-1, -1), 0.4, COLOR_LAVANDA),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, COLOR_FONDO]), ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)
    ]))
    elementos.append(tabla)
    elementos.append(Spacer(1, 1*cm))

    # PIE
    estiloPie = ParagraphStyle("pie", parent=estilos["Normal"], alignment=TA_CENTER, textColor=COLOR_MORADO, fontName="Times-Italic", fontSize=10)
    elementos.append(HRFlowable(width="60%", color=COLOR_DORADO, thickness=.8, hAlign="CENTER"))
    elementos.append(Spacer(1, .3*cm))
    elementos.append(Paragraph("Este documento fue generado automáticamente por ORVEX.", estiloPie))
    elementos.append(Paragraph("Sistema de Gestión e Inventario", estiloPie))
    
    doc.build(elementos)

