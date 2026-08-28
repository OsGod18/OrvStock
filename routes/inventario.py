from flask import Blueprint, render_template, request, jsonify
from database import get_db_connection
from werkzeug.utils import secure_filename
import os
import re

inventario_bp = Blueprint('inventario', __name__, url_prefix='')

# Configuración para carga de archivos
UPLOAD_FOLDER = os.path.join('static', 'imagenes_productos')
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

def allowed_file(filename):
    """Verifica si el archivo es permitido"""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def obtener_kpis():
    """Calcula los KPI: Referencias, Unidades, Valor Total"""
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            cursor.execute('''
                SELECT 
                    COUNT(*) as referencias,
                    COALESCE(SUM(stock), 0) as unidades,
                    COALESCE(SUM(precio_total * stock), 0) as valor_total
                FROM productos 
                WHERE activo = TRUE
            ''')
            resultado = cursor.fetchone()
        
            cursor.execute("""
            SELECT
                COALESCE(
                    SUM(
                        (ganancia + precio_envio) * stock
                    ),
                0) AS ganancia
            FROM productos
            WHERE activo = TRUE
        """)

        ganancia = cursor.fetchone()["ganancia"]

        conn.close()

        referencias = resultado['referencias'] or 0
        unidades = resultado['unidades'] or 0
        valor_total = resultado['valor_total'] or 0
        
        return {
            'referencias': referencias,
            'unidades': unidades,
            'ganancia': "${:,.0f}".format(ganancia), 
            'valor_total': f"${valor_total:,.0f}"

        }
    except Exception as e:
        print(f"Error en obtener_kpis: {e}")
        return {'referencias': 0, 'unidades': 0, 'valor_total': '$0'}

def obtener_productos(filtro=None):
    """Obtiene los productos activos, opcionalmente filtrando por búsqueda"""
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            if filtro:
                # Buscar por ID, Nombre o Marca
                query = """
                SELECT *
                FROM productos
                WHERE activo = TRUE
                AND (
                    LPAD(id_producto,5,'0') LIKE %s
                    OR LOWER(nombre) LIKE %s
                    OR LOWER(marca) LIKE %s
                )
                ORDER BY id_producto DESC
                """

                patron_id = f"%{filtro}%"
                patron_texto = f"%{filtro.lower()}%"

                cursor.execute(
                    query,
                    (
                        patron_id,
                        patron_texto,
                        patron_texto
                    )
                )
                patron = f"%{filtro}%"
                cursor.execute(query, (patron, patron, patron))
            else:
                cursor.execute('''
                    SELECT * FROM productos 
                    WHERE activo = TRUE 
                    ORDER BY id_producto DESC
                ''')
            
            productos = cursor.fetchall()
        conn.close()
        
        return productos
    except Exception as e:
        print(f"Error en obtener_productos: {e}")
        return []

def registrar_historial( tipo_movimiento, id_producto, nombre_producto, marca_producto, imagen_presentacion, precio, cantidad, cliente=None, id_venta=None, razon_eliminacion=None):

    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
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
                razon_eliminacion
            )
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """,
            (
                tipo_movimiento,
                id_producto,
                id_venta,
                nombre_producto,
                marca_producto,
                imagen_presentacion,
                precio,
                cantidad,
                cliente,
                razon_eliminacion
            ))
            conn.commit()
        conn.close()

    except Exception as e:
        print(e)

@inventario_bp.route('/')
def index():
    """Página principal del inventario"""
    productos = obtener_productos()
    kpis = obtener_kpis()
    
    return render_template('inventario.html', productos=productos, kpis=kpis)

@inventario_bp.route('/buscar', methods=['GET'])
def buscar():
    """Busca productos por ID, Nombre o Marca"""
    filtro = request.args.get('q', '').strip()
    
    if filtro:
        productos = obtener_productos(filtro)
    else:
        productos = obtener_productos()
    
    kpis = obtener_kpis()
    
    return render_template('inventario.html', productos=productos, kpis=kpis, filtro_activo=True)

@inventario_bp.route('/api/eliminar/<int:producto_id>', methods=['DELETE'])
def eliminar_producto(producto_id):
    """Marca el producto como inactivo (eliminación lógica)"""
    data = request.get_json()
    razon = data.get("razon", "").strip()
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            # Obtener datos del producto antes de eliminar
            cursor.execute('SELECT * FROM productos WHERE id_producto = %s', (producto_id,))
            producto = cursor.fetchone()
            
            if not producto:
                return jsonify({'success': False, 'error': 'Producto no encontrado'}), 404
            
            # Marcar como inactivo
            cursor.execute('UPDATE productos SET activo = FALSE WHERE id_producto = %s', (producto_id,))
            conn.commit()
            
            # Registrar en historial
            registrar_historial(
                "ELIMINADO",
                producto["id_producto"],
                producto["nombre"],
                producto["marca"],
                producto["imagen_presentacion"],
                producto["precio_total"],
                0,
                None,
                None,
                razon
            )
        
        conn.close()
        
        return jsonify({'success': True, 'mensaje': 'Producto eliminado correctamente'})
    except Exception as e:
        print(f"Error al eliminar: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@inventario_bp.route('/api/obtener-producto/<int:producto_id>', methods=['GET'])
def obtener_producto_detalle(producto_id):
    """Obtiene los datos de un producto para editar"""
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            cursor.execute('''
                SELECT * FROM productos 
                WHERE id_producto = %s AND activo = TRUE
            ''', (producto_id,))
            producto = cursor.fetchone()
        conn.close()
        
        if not producto:
            return jsonify({'success': False, 'error': 'Producto no encontrado'}), 404
        
        return jsonify({
            'success': True,
            'producto': {
                'id': producto['id_producto'],
                'nombre': producto['nombre'],
                'marca': producto['marca'],
                'precio_producto': producto['precio_producto'],
                'precio_envio': producto['precio_envio'],
                'ganancia': producto['ganancia'],
                'precio_total': producto['precio_total'],
                'cantidad_ml': producto['cantidad_ml'],
                'stock': producto['stock'],
                'imagen_presentacion': producto['imagen_presentacion']
            }
        })
    except Exception as e:
        print(f"Error al obtener producto: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@inventario_bp.route('/api/actualizar-producto/<int:producto_id>', methods=['PUT'])
def actualizar_producto(producto_id):
    """Actualiza los datos de un producto"""
    try:
        data = request.get_json()
        
        # Validaciones básicas
        campos_requeridos = ['nombre', 'marca', 'precio_producto', 'precio_envio', 'ganancia', 'stock']
        if not all(data.get(campo) for campo in campos_requeridos if campo != 'stock'):
            return jsonify({'success': False, 'error': 'Todos los campos son obligatorios'}), 400
        
        # Validar que precio y stock sean números
        try:
            precio_producto = float(data['precio_producto'])
            precio_envio = float(data['precio_envio'])
            ganancia = float(data['ganancia'])
            stock = int(data['stock'])
            if precio_producto <= 0:
                return jsonify({'success': False, 'error': 'Precio debe ser mayor que 0'}), 400
            if precio_envio <= 0:
                return jsonify({'success': False, 'error': 'Precio debe ser mayor que 0'}), 400
            if ganancia <= 0:
                return jsonify({'success': False, 'error': 'Precio debe ser mayor que 0'}), 400
            if stock < 0:
                return jsonify({'success': False, 'error': 'Stock no puede ser negativo'}), 400
        except ValueError:
            return jsonify({'success': False, 'error': 'Precio debe ser número y Stock debe ser entero'}), 400
        
        nombre = data.get('nombre', '').strip()
        marca = data.get('marca', '').strip()
        cantidad_ml = data.get('cantidad_ml', '').strip()
        
        # Validar que no haya caracteres especiales en los campos de texto
        campos_texto = {'nombre': nombre, 'marca': marca, 'cantidad_ml': cantidad_ml}
        patron_especiales = r'^[a-zA-Z0-9\s\-áéíóúÁÉÍÓÚñÑ]*$'
        
        for campo, valor in campos_texto.items():
            if valor and not re.match(patron_especiales, valor):
                return jsonify({'success': False, 'error': f'{campo.capitalize()} contiene caracteres no permitidos'}), 400
        
        conn = get_db_connection()
        with conn.cursor() as cursor:
            cursor.execute("""
            SELECT *
            FROM productos
            WHERE id_producto=%s
            AND activo=TRUE
            """,(producto_id,))

            producto_actual = cursor.fetchone()

            if not producto_actual:
                return jsonify({ 'success':False, 'error':'Producto no encontrado' }),404
            stock_anterior = producto_actual["stock"]

            cursor.execute('''
                UPDATE productos 
                SET nombre = %s, marca = %s, precio_producto=%s, precio_envio=%s, ganancia=%s, cantidad_ml = %s, stock = %s
                WHERE id_producto = %s AND activo = TRUE
            ''', (nombre, marca, precio_producto, precio_envio, ganancia, cantidad_ml, stock, producto_id))

            cantidad_surtida = stock - stock_anterior
            conn.commit()

            if cantidad_surtida > 0:
                precio_total = ( precio_producto + precio_envio + ganancia)
                registrar_historial( "SURTIDO", producto_id, nombre, marca, producto_actual["imagen_presentacion"], precio_total, cantidad_surtida, None)
        
        conn.close()
        
        return jsonify({'success': True, 'mensaje': 'Producto actualizado correctamente'})
    except Exception as e:
        print(f"Error al actualizar: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@inventario_bp.route('/api/crear-producto', methods=['POST'])
def crear_producto():
    """Crea un nuevo producto con opción de subir imagen"""
    try:
        # Crear carpeta si no existe
        if not os.path.exists(UPLOAD_FOLDER):
            os.makedirs(UPLOAD_FOLDER)
        
        nombre = request.form.get("nombre","").strip().lower()
        marca = request.form.get("marca","").strip().lower()
        precio_producto = request.form.get("precio_producto", "")
        precio_envio = request.form.get("precio_envio", "")
        ganancia = request.form.get("ganancia", "")
        cantidad_ml = request.form.get('cantidad_ml', '').strip()
        stock = request.form.get('stock', '')
        
        # Validaciones básicas
        if not all([ nombre, marca, precio_producto, precio_envio, ganancia, stock]):
            return jsonify({'success': False, 'error': 'Todos los campos son obligatorios'}), 400
        
        # Validar que precio y stock sean números
        try:
            precio_producto = float(precio_producto)
            precio_envio = float(precio_envio)
            ganancia = float(ganancia)

            precio_total = (
                precio_producto
                + precio_envio
                + ganancia
            )
            precio_total = float(precio_total)
            stock = int(stock)
            if precio_producto <= 0:
                return jsonify({'success': False, 'error': 'Precio debe ser mayor que 0'}), 400
            if precio_envio <= 0:
                return jsonify({'success': False, 'error': 'Precio debe ser mayor que 0'}), 400
            if ganancia <= 0:
                return jsonify({'success': False, 'error': 'Precio debe ser mayor que 0'}), 400
            if precio_total <= 0:
                return jsonify({'success': False, 'error': 'Precio debe ser mayor que 0'}), 400
            if stock < 0:
                return jsonify({'success': False, 'error': 'Stock no puede ser negativo'}), 400
        except ValueError:
            return jsonify({'success': False, 'error': 'Precio debe ser número y Stock debe ser entero'}), 400
        
        # Validar caracteres especiales
        campos_texto = {'nombre': nombre, 'marca': marca, 'cantidad_ml': cantidad_ml}
        patron_especiales = r'^[a-zA-Z0-9\s\-áéíóúÁÉÍÓÚñÑ]*$'
        
        for campo, valor in campos_texto.items():
            if valor and not re.match(patron_especiales, valor):
                return jsonify({'success': False, 'error': f'{campo.capitalize()} contiene caracteres no permitidos'}), 400
        
        # Manejar carga de imagen
        imagen_presentacion = 'sin-imagen.png'
        
        if 'imagen' in request.files:
            archivo = request.files['imagen']
            
            if archivo and archivo.filename != '' and allowed_file(archivo.filename):
                # Generar nombre único para la imagen
                ext = archivo.filename.rsplit('.', 1)[1].lower()
                # Usar timestamp + nombre para evitar conflictos
                import time
                nombre_archivo = f"producto_{int(time.time())}_{secure_filename(nombre)}.{ext}"
                
                # Guardar archivo
                ruta_archivo = os.path.join(UPLOAD_FOLDER, nombre_archivo)
                archivo.save(ruta_archivo)
                
                imagen_presentacion = nombre_archivo
        
        # Guardar en BD
        conn = get_db_connection()
        with conn.cursor() as cursor:
            cursor.execute('''
                INSERT INTO productos
                    ( nombre, marca, precio_producto, precio_envio, ganancia, cantidad_ml, stock, imagen_presentacion )
                    VALUES
                    (%s,%s,%s,%s,%s,%s,%s,%s)
            ''', (nombre, marca, precio_producto, precio_envio, ganancia, cantidad_ml, stock, imagen_presentacion))
            conn.commit()
            
            producto_id = cursor.lastrowid
            
            # Registrar en historial
            descripcion = f"{nombre} (#{producto_id:05d})"
            registrar_historial(
                "AGREGADO",
                producto_id,
                nombre,
                marca,
                imagen_presentacion,
                precio_total,
                stock,
                None
            )
        
        conn.close()
        
        return jsonify({
            'success': True,
            'mensaje': 'Producto creado correctamente',
            'id': producto_id
        })
    except Exception as e:
        print(f"Error al crear: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

