from flask import Flask, render_template, request, jsonify, redirect, url_for, flash
from flask_cors import CORS
import requests
from database import get_db_connection, init_db
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'clave_secreta_contable_cambiala'
CORS(app, resources={
    r"/api/*": {
        "origins": "*",
        "methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        "allow_headers": ["Content-Type"]
    }
})

# URL del Sistema Académico (ajustar según tu configuración)
SISTEMA_ACADEMICO_URL = 'http://192.168.0.10:5000'

# Inicializar BD al arrancar
init_db()

# ========== RUTAS PARA LA INTERFAZ WEB ==========

@app.route('/')
def index():
    """Página principal del sistema contable"""
    conn = get_db_connection()
    
    # Obtener proformas pendientes y pagadas
    proformas_pendientes = conn.execute('''
        SELECT * FROM proformas_pendientes 
        WHERE estado = 'pendiente' 
        ORDER BY fecha_recepcion DESC
    ''').fetchall()
    
    proformas_pagadas = conn.execute('''
        SELECT p.*, pag.numero_comprobante, pag.fecha_pago
        FROM proformas_pendientes p
        JOIN pagos pag ON p.numero_proforma = pag.numero_proforma
        WHERE p.estado = 'pagado'
        ORDER BY pag.fecha_registro DESC
    ''').fetchall()
    
    # Estadísticas
    total_pendientes = len(proformas_pendientes)
    total_pagadas = len(proformas_pagadas)
    monto_pendiente = sum([p['monto'] for p in proformas_pendientes])
    monto_recaudado = sum([p['monto'] for p in proformas_pagadas])
    
    conn.close()
    
    return render_template('index.html', 
                         proformas_pendientes=proformas_pendientes,
                         proformas_pagadas=proformas_pagadas,
                         total_pendientes=total_pendientes,
                         total_pagadas=total_pagadas,
                         monto_pendiente=monto_pendiente,
                         monto_recaudado=monto_recaudado)

@app.route('/registrar-pago')
def formulario_pago():
    """Formulario para registrar un pago"""
    conn = get_db_connection()
    proformas_pendientes = conn.execute('''
        SELECT * FROM proformas_pendientes 
        WHERE estado = 'pendiente' 
        ORDER BY numero_proforma
    ''').fetchall()
    conn.close()
    
    # Agregar la fecha de hoy
    fecha_hoy = datetime.now().strftime('%Y-%m-%d')
    
    return render_template('registrar_pago.html', 
                         proformas=proformas_pendientes,
                         fecha_hoy=fecha_hoy)

@app.route('/pagos', methods=['POST'])
def registrar_pago():
    """Registrar un pago y notificar al sistema académico"""
    try:
        numero_proforma = request.form['numero_proforma']
        numero_comprobante = request.form['numero_comprobante']
        fecha_pago = request.form['fecha_pago']
        
        conn = get_db_connection()
        
        # Verificar que la proforma existe y está pendiente
        proforma = conn.execute('''
            SELECT * FROM proformas_pendientes 
            WHERE numero_proforma = ? AND estado = 'pendiente'
        ''', (numero_proforma,)).fetchone()
        
        if not proforma:
            flash('❌ La proforma no existe o ya fue pagada', 'error')
            conn.close()
            return redirect(url_for('formulario_pago'))
        
        # Verificar que el comprobante no exista
        comprobante_existe = conn.execute('''
            SELECT id FROM pagos WHERE numero_comprobante = ?
        ''', (numero_comprobante,)).fetchone()
        
        if comprobante_existe:
            flash('❌ El número de comprobante ya fue registrado', 'error')
            conn.close()
            return redirect(url_for('formulario_pago'))
        
        # Registrar el pago
        conn.execute('''
            INSERT INTO pagos (numero_proforma, numero_comprobante, codigo_estudiante, monto, fecha_pago)
            VALUES (?, ?, ?, ?, ?)
        ''', (numero_proforma, numero_comprobante, proforma['codigo_estudiante'], 
              proforma['monto'], fecha_pago))
        
        # Actualizar estado de la proforma
        conn.execute('''
            UPDATE proformas_pendientes 
            SET estado = 'pagado' 
            WHERE numero_proforma = ?
        ''', (numero_proforma,))
        
        conn.commit()
        conn.close()
        
        # ========== NOTIFICAR AL SISTEMA ACADÉMICO ==========
        print("=" * 70)
        print(f"🔄 INICIANDO NOTIFICACIÓN AL SISTEMA ACADÉMICO")
        print(f"📍 URL: {SISTEMA_ACADEMICO_URL}/api/proformas/{numero_proforma}")
        
        try:
            # Primero, obtener el id del estudiante del sistema académico
            response_get = requests.get(
                f'{SISTEMA_ACADEMICO_URL}/api/proformas/{numero_proforma}',
                timeout=5
            )
            
            print(f"✅ Código de respuesta (consulta): {response_get.status_code}")
            
            if response_get.status_code == 200:
                datos_academico = response_get.json()
                id_estudiante = datos_academico['id_estudiante']
                
                print(f"📦 ID Estudiante obtenido: {id_estudiante}")
                print(f"📍 Matriculando en: {SISTEMA_ACADEMICO_URL}/api/estudiantes/{id_estudiante}/matricular")
                
                # Notificar la matrícula
                response_put = requests.put(
                    f'{SISTEMA_ACADEMICO_URL}/api/estudiantes/{id_estudiante}/matricular',
                    json={
                        'numero_proforma': numero_proforma,
                        'numero_comprobante': numero_comprobante
                    },
                    timeout=5
                )
                
                print(f"✅ Código de respuesta (matrícula): {response_put.status_code}")
                print(f"📄 Respuesta: {response_put.text}")
                print("=" * 70)
                
                if response_put.status_code == 200:
                    flash(f'✅ Pago registrado con comprobante {numero_comprobante} y estudiante matriculado exitosamente', 'success')
                else:
                    flash(f'⚠️ Pago registrado con comprobante {numero_comprobante}, pero hubo un problema al matricular al estudiante', 'warning')
            else:
                print(f"❌ Error al consultar proforma: {response_get.status_code}")
                print("=" * 70)
                flash(f'⚠️ Pago registrado con comprobante {numero_comprobante}, pero no se pudo consultar datos del estudiante', 'warning')
                
        except requests.exceptions.ConnectionError as e:
            print(f"❌ ERROR DE CONEXIÓN: {str(e)}")
            print("=" * 70)
            flash(f'⚠️ Pago registrado con comprobante {numero_comprobante}, pero el sistema académico no está disponible', 'warning')
            
        except requests.exceptions.Timeout as e:
            print(f"❌ TIMEOUT: {str(e)}")
            print("=" * 70)
            flash(f'⚠️ Pago registrado con comprobante {numero_comprobante}, pero el sistema académico no respondió a tiempo', 'warning')
            
        except Exception as e:
            print(f"❌ ERROR GENERAL: {str(e)}")
            print("=" * 70)
            flash(f'⚠️ Pago registrado con comprobante {numero_comprobante}, pero hubo un error: {str(e)}', 'warning')
        
        return redirect(url_for('index'))
        
    except Exception as e:
        flash(f'❌ Error al registrar pago: {str(e)}', 'error')
        return redirect(url_for('formulario_pago'))

# ========== API PARA COMUNICACIÓN CON SISTEMA ACADÉMICO ==========

@app.route('/api/pagos/registrar-proforma', methods=['POST'])
def recibir_proforma():
    """
    Endpoint para recibir notificaciones de nuevas proformas 
    desde el Sistema Académico
    """
    try:
        data = request.get_json()
        
        print("=" * 70)
        print("📩 RECIBIENDO PROFORMA DEL SISTEMA ACADÉMICO")
        print(f"📦 Datos recibidos: {data}")
        
        # Validar datos requeridos (ahora es 'curso' en lugar de 'carrera')
        campos_requeridos = ['numero_proforma', 'codigo_estudiante', 'nombre_completo', 'curso', 'monto']
        for campo in campos_requeridos:
            if campo not in data:
                print(f"❌ Falta el campo: {campo}")
                print("=" * 70)
                return jsonify({'error': f'Falta el campo: {campo}'}), 400
        
        conn = get_db_connection()
        
        # Verificar si la proforma ya existe
        existe = conn.execute(
            'SELECT id FROM proformas_pendientes WHERE numero_proforma = ?',
            (data['numero_proforma'],)
        ).fetchone()
        
        if existe:
            print(f"⚠️ La proforma {data['numero_proforma']} ya existe")
            print("=" * 70)
            conn.close()
            return jsonify({'mensaje': 'La proforma ya existe en el sistema'}), 200
        
        # Insertar la proforma (con 'curso' en lugar de 'carrera')
        conn.execute('''
            INSERT INTO proformas_pendientes 
            (numero_proforma, codigo_estudiante, nombre_completo, curso, monto)
            VALUES (?, ?, ?, ?, ?)
        ''', (data['numero_proforma'], data['codigo_estudiante'], 
              data['nombre_completo'], data['curso'], data['monto']))
        
        conn.commit()
        conn.close()
        
        print(f"✅ Proforma {data['numero_proforma']} registrada exitosamente")
        print("=" * 70)
        
        return jsonify({
            'mensaje': 'Proforma registrada exitosamente',
            'numero_proforma': data['numero_proforma']
        }), 200
        
    except Exception as e:
        print(f"❌ ERROR al recibir proforma: {str(e)}")
        print("=" * 70)
        return jsonify({'error': str(e)}), 500

@app.route('/api/proformas', methods=['GET'])
def listar_proformas():
    """Listar todas las proformas (opcional, para debugging)"""
    try:
        conn = get_db_connection()
        proformas = conn.execute('SELECT * FROM proformas_pendientes').fetchall()
        conn.close()
        
        return jsonify([dict(p) for p in proformas]), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5001, debug=True)