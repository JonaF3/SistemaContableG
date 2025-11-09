import sqlite3
from datetime import datetime

DATABASE = 'contable.db'

def get_db_connection():
    """Establece conexión con la base de datos"""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Inicializa la base de datos con las tablas necesarias"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Tabla de proformas recibidas del sistema académico
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS proformas_pendientes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            numero_proforma TEXT UNIQUE NOT NULL,
            codigo_estudiante TEXT NOT NULL,
            nombre_completo TEXT NOT NULL,
            curso TEXT NOT NULL,
            monto REAL NOT NULL,
            fecha_recepcion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            estado TEXT DEFAULT 'pendiente'
        )
    ''')
    
    # Tabla de pagos registrados
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS pagos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            numero_proforma TEXT NOT NULL,
            numero_comprobante TEXT UNIQUE NOT NULL,
            codigo_estudiante TEXT NOT NULL,
            monto REAL NOT NULL,
            fecha_pago DATE NOT NULL,
            fecha_registro TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            estado TEXT DEFAULT 'registrado',
            FOREIGN KEY (numero_proforma) REFERENCES proformas_pendientes(numero_proforma)
        )
    ''')
    
    conn.commit()
    conn.close()
    print("✅ Base de datos contable inicializada correctamente")

if __name__ == '__main__':
    init_db()