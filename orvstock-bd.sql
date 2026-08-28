
-- ======================================================
--              BASE DE DATOS ORVSTOCK
-- ======================================================

    DROP DATABASE IF EXISTS orvex_db;
    CREATE DATABASE IF NOT EXISTS orvex_db;
    USE orvex_db;
    

-- ======================================================
-- TABLA PRODUCTOS
-- ======================================================

CREATE TABLE productos(
    id_producto INT AUTO_INCREMENT PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL,
    marca VARCHAR(100) NOT NULL,
    -- Valor original del producto
    precio_producto DOUBLE NOT NULL,
    -- Ganancia de Jessica
    ganancia DOUBLE NOT NULL DEFAULT 0,
    -- Valor del envío
    precio_envio DOUBLE NOT NULL DEFAULT 0,
    -- Precio final de venta
    precio_total DOUBLE
    GENERATED ALWAYS AS
    (
        precio_producto +
        ganancia +
        precio_envio
    ) STORED,
    cantidad_ml VARCHAR(50),
    stock INT DEFAULT 0,
    activo BOOLEAN DEFAULT TRUE,
    imagen_presentacion VARCHAR(255)

);

-- ======================================================
-- TABLA CLIENTES
-- ======================================================

CREATE TABLE clientes(
    id_cliente INT AUTO_INCREMENT PRIMARY KEY,
    nombre_completo VARCHAR(150) NOT NULL,
    cc VARCHAR(20) UNIQUE NOT NULL,
    telefono VARCHAR(20),
    correo VARCHAR(100)

);

-- ======================================================
-- TABLA VENTAS
-- ======================================================

CREATE TABLE ventas(
    id_venta INT AUTO_INCREMENT PRIMARY KEY,
    id_cliente INT,
    fecha_venta DATETIME DEFAULT CURRENT_TIMESTAMP,
    total_venta DOUBLE NOT NULL,
    descuento DOUBLE DEFAULT 0,
    valor_descuento DOUBLE DEFAULT 0,
    FOREIGN KEY(id_cliente)
    REFERENCES clientes(id_cliente)
    ON DELETE RESTRICT
);

-- ======================================================
-- DETALLE VENTAS
-- ======================================================

CREATE TABLE detalle_ventas(
    id_detalle_venta INT AUTO_INCREMENT PRIMARY KEY,
    id_venta INT NOT NULL,
    id_producto INT NULL,
    cantidad_vendida INT NOT NULL,
    -- Siempre almacena el precio final vendido
    precio_unitario DOUBLE NOT NULL,
    descuento DOUBLE DEFAULT 0,
    FOREIGN KEY(id_venta)
    REFERENCES ventas(id_venta)
    ON DELETE CASCADE,
    FOREIGN KEY(id_producto)
    REFERENCES productos(id_producto)
    ON DELETE SET NULL

);

-- ======================================================
-- HISTORIAL DE MOVIMIENTOS
-- ======================================================

CREATE TABLE historial_movimientos(
    id INT AUTO_INCREMENT PRIMARY KEY,
    tipo_movimiento ENUM(
		'AGREGADO',
		'SURTIDO',
		'VENDIDO',
		'ELIMINADO',
		'PERDIDA'
    ) NOT NULL,
    id_producto INT NULL,
    id_venta INT NULL,
    nombre_producto VARCHAR(120) NOT NULL,
    marca_producto VARCHAR(80) NOT NULL,
    imagen_presentacion VARCHAR(255),
    -- Snapshot del precio final del momento
    precio_total DOUBLE NOT NULL,
    cantidad INT NOT NULL,
    cliente VARCHAR(120),
    fecha_movimiento DATETIME DEFAULT CURRENT_TIMESTAMP,
    razon_eliminacion VARCHAR(100) NULL,
    razon_perdida VARCHAR(255) NULL,
	aplica_reposicion BOOLEAN DEFAULT FALSE,
    costo_perdida DOUBLE DEFAULT 0,
    costo_producto DOUBLE DEFAULT 0,
    FOREIGN KEY(id_producto)
    REFERENCES productos(id_producto)
    ON DELETE SET NULL,
    FOREIGN KEY(id_venta)
    REFERENCES ventas(id_venta)
    ON DELETE SET NULL

);


-- ======================================================
-- FACTURAS PDF
-- ======================================================

CREATE TABLE facturas(

    id_factura INT AUTO_INCREMENT PRIMARY KEY,
    id_venta INT NOT NULL,
    ruta_pdf VARCHAR(255) NOT NULL,
    fecha_generacion DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(id_venta)
    REFERENCES ventas(id_venta)
    ON DELETE CASCADE

);

-- ======================================================
-- CONSULTAS RAPIDAS
-- ======================================================

SELECT * FROM productos;

SELECT * FROM clientes;

SELECT * FROM ventas;

SELECT * FROM detalle_ventas;

SELECT * FROM historial_movimientos;

SELECT * FROM facturas;



-- ======================================================
-- LIMPIAR BASE DE DATOS
-- ======================================================

SET FOREIGN_KEY_CHECKS=0;

TRUNCATE detalle_ventas;

TRUNCATE facturas;

TRUNCATE historial_movimientos;

TRUNCATE ventas;

TRUNCATE clientes;

TRUNCATE productos;

SET FOREIGN_KEY_CHECKS=1;
