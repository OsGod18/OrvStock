import pymysql

# Configuración de conexión a MySQL
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': 'omarstiven123',
    'database': 'orvex_db',
    'charset': 'utf8mb4',
    'cursorclass': pymysql.cursors.DictCursor
}

def get_db_connection():
    """Conecta a la base de datos MySQL"""
    return pymysql.connect(**DB_CONFIG)
