
import os
import re
from datetime import datetime
from xml.sax.saxutils import escape

from flask import (
    Blueprint, render_template, request, redirect, url_for,
    session, send_file, flash, get_flashed_messages, current_app
)

from reportlab.lib.pagesizes import letter
from reportlab.lib.units import cm
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, HRFlowable
)

from database import get_db_connection


vender_bp = Blueprint('vender', __name__, url_prefix='/ventas')


# ============================================================
#  PALETA DE COLORES ORVEX (usada en la factura PDF)
# ============================================================
COLOR_MORADO = colors.HexColor('#19082B')
COLOR_LAVANDA = colors.HexColor('#9B8EAF')
COLOR_DORADO = colors.HexColor('#9A7B00')   # versión "imprimible" del dorado #FFD700
COLOR_FONDO = colors.HexColor('#F7F5FB')
COLOR_TEXTO = colors.HexColor('#333333')


# ============================================================
#  VALIDACIONES DE DATOS DEL CLIENTE
# ============================================================

def validar_nombre(valor):
    valor = (valor or '').strip()
    if not valor:
        return 'El nombre no puede estar vacío.'
    if any(c.isdigit() for c in valor):
        return 'El nombre no puede contener números.'
    if len(valor) < 3:
        return 'El nombre debe tener al menos 3 letras.'
    solo_letras = valor.replace(' ', '').lower()
    if len(set(solo_letras)) == 1:
        return 'El nombre no puede ser la misma letra repetida.'
    return None


def validar_documento(valor):
    valor = (valor or '').strip()
    if not valor:
        return 'El documento no puede estar vacío.'
    if not valor.isdigit():
        return 'El documento no permite letras.'
    if len(valor) <= 6:
        return 'El documento debe tener mínimo 6 dígitos.'
    if len(valor) > 11:
        return 'El documento debe tener máximo 11 dígitos.'
    if len(set(valor)) == 1:
        return 'El documento no puede ser un mismo número repetido.'
    return None


def validar_telefono(valor):
    valor = (valor or '').strip()
    if not valor:
        return 'El teléfono no puede estar vacío.'
    if not valor.isdigit():
        return 'El teléfono no permite letras.'
    if len(valor) != 10:
        return 'El teléfono debe contener exactamente 10 dígitos.'
    if len(set(valor)) == 1:
        return 'El teléfono no puede ser un mismo número repetido.'
    return None


def validar_correo(valor):
    valor = (valor or '').strip()
    if not valor:
        return 'El correo no puede estar vacío.'
    usuario = valor.split('@')[0]
    if usuario and len(set(usuario.lower())) == 1:
        return 'El correo no puede ser la misma letra o número repetido.'
    if not re.match(r'^[^\s@]+@[^\s@]+\.[^\s@]+$', valor):
        return 'El correo no tiene un formato válido.'
    return None


# ============================================================
#  AUXILIARES DE CARRITO / SESIÓN
# ============================================================

def _obtener_carrito():
    return session.get('carrito', [])


def _guardar_datos_cliente_temporales():
    """Conserva lo escrito en #contenedor-datos-cliente cuando el administrador
    agrega o elimina productos del carrito (botones '+' y '🗑'), para que no
    pierda lo digitado al recargarse la sección.

    Solo se actualiza si la petición viene del formulario principal de
    ventas.html (que siempre incluye estos 4 campos). El formulario "+CART"
    de inventario.html no los incluye, por lo que no se sobreescribe nada.
    """
    if 'nombre' in request.form:
        session['cliente_temp'] = {
            'nombre': request.form.get('nombre', ''),
            'documento': request.form.get('documento', ''),
            'telefono': request.form.get('telefono', ''),
            'correo': request.form.get('correo', ''),
        }
        session['descuento_temp'] = request.form.get(
            'descuento',
            '0'
        )
        session.modified = True


def _carpeta_facturas():
    carpeta = os.path.join(current_app.root_path, 'static', 'facturas')
    os.makedirs(carpeta, exist_ok=True)
    return carpeta


def _agrupar_carrito(carrito):
    """Agrupa productos repetidos del carrito (mismo ID) para presentarlos
    con su cantidad y subtotal en la factura PDF."""
    agrupados = {}
    orden = []
    for item in carrito:
        pid = item['id_producto']
        if pid not in agrupados:
            agrupados[pid] = {
                'id_producto': pid,
                'nombre': item['nombre'],
                'marca': item.get('marca', ''),
                'precio_unitario': float(item['precio']),
                'cantidad': 0,
            }
            orden.append(pid)
        agrupados[pid]['cantidad'] += 1
    return [agrupados[pid] for pid in orden]


# ============================================================
#  RUTAS
# ============================================================

@vender_bp.route('/', methods=['GET'])
def ventas():
    carrito = _obtener_carrito()
    total = sum(float(item['precio']) for item in carrito)
    cliente = session.get('cliente_temp', {})

    # Mensaje de resultado de la búsqueda por ID ("+"), mostrado una sola vez
    mensaje_busqueda = None
    exitos = get_flashed_messages(category_filter=['busqueda-exito'])
    fallos = get_flashed_messages(category_filter=['busqueda-error'])
    if exitos:
        mensaje_busqueda = {'tipo': 'exito', 'texto': exitos[0]}
    elif fallos:
        mensaje_busqueda = {'tipo': 'error', 'texto': fallos[0]}

    venta_exitosa = request.args.get('venta_exitosa') == '1'
    factura = request.args.get('factura')

    carrito_vacio = request.args.get('carrito_vacio') == '1'

    return render_template(
        'ventas.html',
        carrito=carrito,
        total=total,
        cliente=cliente,
        errores={},
        mensaje_busqueda=mensaje_busqueda,
        venta_exitosa=venta_exitosa,
        factura=factura,
        carrito_vacio=carrito_vacio
    )


@vender_bp.route('/agregar', methods=['POST'])
def agregar():
    """Maneja dos orígenes distintos con la misma ruta:
      1) Botón "+CART" de inventario.html  -> envía 'producto_id' (hidden)
      2) Barra de búsqueda de ventas.html  -> envía 'q' (ID escrito por el admin)
    """
    _guardar_datos_cliente_temporales()

    producto_id = (request.form.get('producto_id') or '').strip()
    query = (request.form.get('q') or '').strip()

    es_busqueda = bool(query) and not producto_id
    id_objetivo = producto_id or query

    if not id_objetivo:

        flash(
            "Ingrese un ID",
            "busqueda-error"
        )

        return redirect(
            url_for('vender.ventas')
        )

    try:
        id_producto = int(id_objetivo)
    except ValueError:

        flash(
            "Producto no encontrado",
            "busqueda-error"
        )

        return redirect(
            url_for('vender.ventas')
        )

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM productos WHERE id_producto = %s AND activo = TRUE",
        (id_producto,)
    )
    producto = cursor.fetchone()
    cursor.close()
    conn.close()

    if not producto:

        flash(
            "Producto no encontrado",
            "busqueda-error"
        )

        return redirect(
            url_for('vender.ventas')
        )

    carrito = _obtener_carrito()
    cantidad_en_carrito = sum(
        1 for item in carrito if item['id_producto'] == producto['id_producto']
    )

    if cantidad_en_carrito + 1 > producto['stock']:
        flash('Stock insuficiente para agregar este producto', 'busqueda-error')
        return redirect(url_for('vender.ventas'))

    carrito.append({
        'id_producto': producto['id_producto'],
        'nombre': producto['nombre'],
        'marca': producto['marca'],
        'precio': float(producto['precio_total']),
        'imagen_presentacion': producto['imagen_presentacion'],
    })
    session['carrito'] = carrito
    session.modified = True

    if es_busqueda:

        flash(
            "Producto encontrado",
            "busqueda-exito"
        )

    return redirect(url_for('vender.ventas'))


@vender_bp.route('/eliminar/<int:index>', methods=['POST'])
def eliminar(index):
    _guardar_datos_cliente_temporales()
    carrito = _obtener_carrito()
    if 0 <= index < len(carrito):
        carrito.pop(index)
        session['carrito'] = carrito
        session.modified = True
    return redirect(url_for('vender.ventas'))


@vender_bp.route('/descartar', methods=['POST'])
def descartar():
    session.pop('carrito', None)
    session.pop('cliente_temp', None)
    # Ajustar si la ruta principal de inventario tiene otro endpoint/blueprint.
    return redirect('/')


@vender_bp.route('/procesar', methods=['POST'])
def procesar():
    carrito = _obtener_carrito()

    nombre = (request.form.get('nombre') or '').strip()
    documento = (request.form.get('documento') or '').strip()
    telefono = (request.form.get('telefono') or '').strip()
    correo = (request.form.get('correo') or '').strip()
    descuento = request.form.get('descuento', '0').strip()

    cliente = {'nombre': nombre, 'documento': documento, 'telefono': telefono, 'correo': correo}

    errores = {}
    try:
        valor_descuento = float(descuento)
    except ValueError:
        valor_descuento = 0

    if valor_descuento < 0:
        valor_descuento = 0
    nombre_err = validar_nombre(nombre)
    if nombre_err:
        errores['nombre'] = nombre_err

    documento_err = validar_documento(documento)
    if documento_err:
        errores['documento'] = documento_err

    telefono_err = validar_telefono(telefono)
    if telefono_err:
        errores['telefono'] = telefono_err

    correo_err = validar_correo(correo)
    if correo_err:
        errores['correo'] = correo_err

    if not carrito:
        return redirect(
            url_for(
                'vender.ventas',
                carrito_vacio=1
            )
        )

    if errores:
        session['cliente_temp'] = cliente
        session.modified = True
        total = sum(float(item['precio']) for item in carrito)
        return render_template(
            'ventas.html', carrito=carrito, total=total, cliente=cliente,
            errores=errores, mensaje_busqueda=None,
            venta_exitosa=False, factura=None,
        )

    subtotal = sum(float(item['precio']) for item in carrito)

    if valor_descuento > subtotal:
        valor_descuento = subtotal

    total = subtotal - valor_descuento

    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        # --- Cliente: crear o actualizar por número de documento ---
        cursor.execute("SELECT id_cliente FROM clientes WHERE cc = %s", (documento,))
        fila_cliente = cursor.fetchone()
        if fila_cliente:

            id_cliente=fila_cliente["id_cliente"]

            cursor.execute(
                """
                UPDATE clientes
                SET
                nombre_completo=%s,
                telefono=%s,
                correo=%s
                WHERE id_cliente=%s
                """,
                (
                    nombre,
                    telefono,
                    correo,
                    id_cliente
                )
            )

        else:

            cursor.execute(
                """
                INSERT INTO clientes
                (nombre_completo,cc,telefono,correo)
                VALUES(%s,%s,%s,%s)
                """,
                (
                    nombre,
                    documento,
                    telefono,
                    correo
                )
            )

            cursor.execute(
                "SELECT LAST_INSERT_ID() id"
            )

            id_cliente=cursor.fetchone()["id"]


        # Crear SIEMPRE la venta

        cursor.execute(
            """
            INSERT INTO ventas
            (id_cliente,total_venta,descuento,valor_descuento)
            VALUES(%s,%s,%s,%s)
            """,
            (
                id_cliente,
                total,
                valor_descuento,
                valor_descuento
            ))

        cursor.execute(
        "SELECT LAST_INSERT_ID() id"
        )

        id_venta=cursor.fetchone()["id"]


        # --- Detalle, descuento de stock e historial de movimientos ---
        for item in carrito:
            cursor.execute(
                "INSERT INTO detalle_ventas "
                "(id_venta, id_producto, cantidad_vendida, precio_unitario,descuento) "
                "VALUES (%s, %s, %s, %s, %s)",
                (id_venta, item['id_producto'], 1, item['precio'], valor_descuento)
            )
            cursor.execute(
                """
                UPDATE productos
                SET stock = stock - 1
                WHERE id_producto = %s
                AND stock > 0
                """,
                (item["id_producto"],)
            )
            if cursor.rowcount == 0:

                raise Exception(
                    "Stock insuficiente"
                )
            
            cursor.execute("""
                SELECT
                    precio_producto,
                    ganancia,
                    precio_envio
                FROM productos
                WHERE id_producto=%s
                """, (item["id_producto"],))

            costos = cursor.fetchone()

            cursor.execute(
                """
                INSERT INTO historial_movimientos
                (
                    tipo_movimiento,
                    id_producto,
                    id_venta,
                    nombre_producto,
                    marca_producto,
                    imagen_presentacion,
                    precio_total,
                    costo_producto,
                    cantidad,
                    cliente
                )
                VALUES ( %s,%s,%s,%s,%s,%s,%s,%s,%s,%s )
                """,
                (
                    "VENDIDO",
                    item["id_producto"],
                    id_venta,
                    item["nombre"],
                    item["marca"],
                    item["imagen_presentacion"],
                    item["precio"],
                    costos["precio_producto"],   # ← snapshot
                    1,
                    nombre
                )
            )
        
        conn.commit()

        cursor.execute("SELECT fecha_venta FROM ventas WHERE id_venta = %s", (id_venta,))
        fecha_venta = cursor.fetchone()['fecha_venta']

    except Exception as exc:
        conn.rollback()
        cursor.close()
        conn.close()
        session['cliente_temp'] = cliente
        session.modified = True
        return render_template(
            'ventas.html', carrito=carrito, total=total, cliente=cliente,
            errores={'carrito': 'Ocurrió un error al procesar la venta: %s' % exc},
            mensaje_busqueda=None, venta_exitosa=False, factura=None,
        )

    cursor.close()
    conn.close()

    if not isinstance(fecha_venta, datetime):
        fecha_venta = datetime.now()

    # --- Generar factura PDF ---
    nombre_archivo = "factura_%d.pdf" % id_venta
    ruta_factura = os.path.join(_carpeta_facturas(), nombre_archivo)
    _generar_factura_pdf(ruta_factura, cliente, carrito, subtotal, total, valor_descuento, fecha_venta, id_venta)
    conn=get_db_connection()
    cursor=conn.cursor()

    cursor.execute("""
    INSERT INTO facturas
    (id_venta,ruta_pdf)
    VALUES
    (%s,%s)
    """,
    (id_venta,nombre_archivo)
    )

    conn.commit()
    cursor.close()
    conn.close()

    # --- Vaciar carrito y datos temporales ---
    session['carrito'] = []
    session.pop('cliente_temp', None)
    session.pop('descuento_temp', None)
    session.modified = True

    return redirect(url_for('vender.ventas', venta_exitosa=1, factura=nombre_archivo))


@vender_bp.route('/factura/<nombre_archivo>')
def descargar_factura(nombre_archivo):
    if not re.match(r'^factura_\d+\.pdf$', nombre_archivo):
        return redirect(url_for('vender.ventas'))

    ruta = os.path.join(_carpeta_facturas(), nombre_archivo)
    if not os.path.exists(ruta):
        return redirect(url_for('vender.ventas'))

    return send_file(
        ruta,
        as_attachment=True,
        download_name='Factura_Orvex_%s' % nombre_archivo,
        mimetype='application/pdf',
    )


# ============================================================
#  GENERACIÓN DE LA FACTURA EN PDF
# ============================================================

def _generar_factura_pdf(ruta_salida, cliente, carrito, subtotal, total, valor_descuento, fecha_venta, id_venta):
    doc = SimpleDocTemplate(
        ruta_salida, pagesize=letter,
        topMargin=1.5 * cm, bottomMargin=1.5 * cm,
        leftMargin=2 * cm, rightMargin=2 * cm,
    )

    estilos = getSampleStyleSheet()
    elementos = []

    # --- Encabezado de marca ---
    estilo_marca = ParagraphStyle(
        'marca', parent=estilos['Title'], fontName='Times-Bold',
        fontSize=28, textColor=colors.HexColor('#FFD700'),
        alignment=TA_CENTER, spaceAfter=2,
    )
    estilo_subtitulo = ParagraphStyle(
        'subtitulo', parent=estilos['Normal'], fontName='Times-Italic',
        fontSize=11, textColor=colors.white, alignment=TA_CENTER,
    )

    encabezado = Table(
        [
            [Paragraph('ORVEX', estilo_marca)],
            [Paragraph('Perfumería de Jessica De la peña \u2014 Factura de venta', estilo_subtitulo)],
        ],
        colWidths=[doc.width],
    )
    encabezado.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), COLOR_MORADO),
        ('TOPPADDING', (0, 0), (-1, 0), 14),
        ('BOTTOMPADDING', (0, -1), (-1, -1), 14),
    ]))
    elementos.append(encabezado)
    elementos.append(Spacer(1, 0.6 * cm))

    # --- Datos de la factura ---
    estilo_etiqueta = ParagraphStyle(
        'etiqueta', parent=estilos['Normal'], fontName='Helvetica-Bold',
        fontSize=10, textColor=COLOR_MORADO,
    )
    estilo_normal = ParagraphStyle(
        'normal', parent=estilos['Normal'], fontName='Helvetica',
        fontSize=10, textColor=COLOR_TEXTO,
    )
    estilo_normal_d = ParagraphStyle('normal_d', parent=estilo_normal, alignment=TA_RIGHT)

    fecha_str = fecha_venta.strftime('%d/%m/%Y - %I:%M %p')

    info = Table(
        [[
            Paragraph('FACTURA N\u00ba %05d' % id_venta, estilo_etiqueta),
            Paragraph('Fecha: %s' % fecha_str, estilo_normal_d),
        ]],
        colWidths=[doc.width / 2, doc.width / 2],
    )
    info.setStyle(TableStyle([
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    elementos.append(info)
    elementos.append(Spacer(1, 0.2 * cm))
    elementos.append(HRFlowable(width='100%', color=COLOR_LAVANDA, thickness=1))
    elementos.append(Spacer(1, 0.5 * cm))

    # --- Datos del cliente ---
    elementos.append(Paragraph('DATOS DEL CLIENTE', estilo_etiqueta))
    elementos.append(Spacer(1, 0.15 * cm))

    datos_cliente = Table(
        [
            [Paragraph('Nombre completo', estilo_etiqueta), Paragraph(escape(cliente['nombre']), estilo_normal)],
            [Paragraph('Documento (C.C.)', estilo_etiqueta), Paragraph(escape(cliente['documento']), estilo_normal)],
            [Paragraph('Teléfono', estilo_etiqueta), Paragraph(escape(cliente['telefono']), estilo_normal)],
            [Paragraph('Correo', estilo_etiqueta), Paragraph(escape(cliente['correo']), estilo_normal)],
        ],
        colWidths=[4.5 * cm, doc.width - 4.5 * cm],
    )
    datos_cliente.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), COLOR_FONDO),
        ('BOX', (0, 0), (-1, -1), 0.6, COLOR_LAVANDA),
        ('INNERGRID', (0, 0), (-1, -1), 0.3, colors.white),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING', (0, 0), (-1, -1), 12),
    ]))
    elementos.append(datos_cliente)
    elementos.append(Spacer(1, 0.7 * cm))

    # --- Tabla de productos ---
    elementos.append(Paragraph('PRODUCTOS ADQUIRIDOS', estilo_etiqueta))
    elementos.append(Spacer(1, 0.15 * cm))

    estilo_header = ParagraphStyle(
        'header', parent=estilos['Normal'], fontName='Helvetica-Bold',
        fontSize=9, textColor=colors.white, alignment=TA_CENTER,
    )
    estilo_celda = ParagraphStyle(
        'celda', parent=estilos['Normal'], fontName='Helvetica',
        fontSize=9.5, textColor=COLOR_TEXTO, alignment=TA_CENTER
    )
    estilo_celda_c = ParagraphStyle('celda_c', parent=estilo_celda, alignment=TA_CENTER)
    estilo_precio = ParagraphStyle(
        'precio', parent=estilo_celda, alignment=TA_CENTER,
        fontName='Helvetica-Bold', textColor=COLOR_DORADO,
    )

    filas = [[
        Paragraph('ID', estilo_header),
        Paragraph('Producto', estilo_header),
        Paragraph('Marca', estilo_header),
        Paragraph('Cant.', estilo_header),
        Paragraph('Precio unit.', estilo_header),
        Paragraph('Subtotal', estilo_header),
    ]]

    for item in _agrupar_carrito(carrito):
        subtotal_producto = item['precio_unitario'] * item['cantidad']
        filas.append([
            Paragraph('%05d' % item['id_producto'], estilo_celda_c),
            Paragraph(escape(item['nombre']), estilo_celda),
            Paragraph(escape(item['marca']), estilo_celda),
            Paragraph(str(item['cantidad']), estilo_celda_c),
            Paragraph('$ {:,.0f}'.format(item['precio_unitario']), estilo_precio),
            Paragraph('$ {:,.0f}'.format(subtotal_producto), estilo_precio)
        ])

    anchos = [1.8 * cm, doc.width - (1.8 + 3.2 + 1.5 + 3 + 3) * cm, 3.2 * cm, 1.5 * cm, 3 * cm, 3 * cm]

    tabla_productos = Table(filas, colWidths=anchos, repeatRows=1)
    tabla_productos.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), COLOR_MORADO),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, COLOR_FONDO]),
        ('LINEBELOW', (0, 0), (-1, -1), 0.3, COLOR_LAVANDA),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    elementos.append(tabla_productos)
    elementos.append(Spacer(1, 0.5 * cm))

    # --- Total ---
    estilo_total_etq = ParagraphStyle(
        'total_etq', parent=estilos['Normal'], fontName='Times-Bold',
        fontSize=13, textColor=COLOR_MORADO, alignment=TA_RIGHT,
    )
    estilo_total_val = ParagraphStyle(
        'total_val', parent=estilos['Normal'], fontName='Times-Bold',
        fontSize=17, textColor=COLOR_DORADO, alignment=TA_RIGHT, leading=15,
    )
    
    if valor_descuento > 0:
        tabla_descuento = Table(
            [[
                Paragraph( f"Subtotal", estilo_total_etq ),
                Paragraph( "$ {:,.0f}".format(subtotal), estilo_total_val),
            ],
            [
                Paragraph("Descuento",estilo_total_etq),
                Paragraph( "- $ {:,.0f}".format(valor_descuento), estilo_total_val),
            ]],
            colWidths=[doc.width - 4 * cm, 4 * cm]
        )

        tabla_descuento.setStyle(TableStyle([
            ('TOPPADDING', (0,0), (-1,-1), 6)
        ]))

        elementos.append(tabla_descuento)
        elementos.append(Spacer(1, 0.2 * cm))

    tabla_total = Table(
        [[
            Paragraph('TOTAL A PAGAR', estilo_total_etq),
            Paragraph('$ {:,.0f}'.format(total), estilo_total_val),
        ]],
        colWidths=[doc.width - 4 * cm, 4 * cm],
    )
    tabla_total.setStyle(TableStyle([
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('VALIGN', (0,0), (-1,-1), 'BOTTOM'),
    ]))
    elementos.append(tabla_total)
    elementos.append(Spacer(1, 1.5 * cm))

    # --- Mensaje de agradecimiento ---
    estilo_agradecimiento = ParagraphStyle(
        'agradecimiento', parent=estilos['Normal'], fontName='Times-Italic',
        fontSize=12, textColor=COLOR_MORADO, alignment=TA_CENTER, leading=17,
    )
    estilo_firma = ParagraphStyle(
        'firma', parent=estilos['Normal'], fontName='Times-Bold',
        fontSize=10.5, textColor=COLOR_DORADO, alignment=TA_CENTER, spaceBefore=6,
    )

    elementos.append(HRFlowable(width='55%', color=colors.HexColor('#FFD700'), thickness=0.75, hAlign='CENTER'))
    elementos.append(Spacer(1, 0.5 * cm))
    elementos.append(Paragraph(
        '\u201cMuchas gracias por tu compra, te deseo muchos \u00e9xitos\u201d',
        estilo_agradecimiento,
    ))
    elementos.append(Paragraph('\u2014 Jessica De la Pe\u00f1a, CEO de Orvex', estilo_firma))

    doc.build(elementos)