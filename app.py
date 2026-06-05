from flask import Flask, render_template, request, jsonify, send_file, redirect, url_for
from flask_sqlalchemy import SQLAlchemy
import qrcode
import io
from io import BytesIO
from datetime import datetime
import uuid
import pandas as pd
import os
from werkzeug.utils import secure_filename
from PIL import Image

app = Flask(__name__)

# Configuración de la base de datos (SQLite local para desarrollo)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///inventario.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# ==========================================
# MODELOS DE BASE DE DATOS
# ==========================================

class Producto(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(150), nullable=False)
    # Usaremos Float para manejar los precios en COP sin problemas
    precio = db.Column(db.Float, nullable=False) 
    stock = db.Column(db.Integer, default=0)
    # Imagen del producto optimizada
    imagen = db.Column(db.String(255), default='default.png')
    # Genera un código único al azar para el QR
    codigo_uuid = db.Column(db.String(36), unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    # Nuestro salvavidas: el borrado lógico
    activo = db.Column(db.Boolean, default=True) 
    fecha_creacion = db.Column(db.DateTime, default=datetime.now)

class Movimiento(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    producto_id = db.Column(db.Integer, db.ForeignKey('producto.id'), nullable=False)
    producto = db.relationship('Producto', backref='movimientos')
    tipo = db.Column(db.String(10), nullable=False) # 'ENTRADA' o 'SALIDA'
    cantidad = db.Column(db.Integer, nullable=False)
    stock_resultante = db.Column(db.Integer, nullable=True)
    fecha = db.Column(db.DateTime, default=datetime.now)

# ==========================================
# RUTAS BÁSICAS
# ==========================================

@app.route('/')
def index():
    return render_template('dashboard.html')

# Carpeta temporal para guardar los Excel que se suban
app.config['UPLOAD_FOLDER'] = 'uploads'
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

@app.route('/admin/importar', methods=['GET', 'POST'])
def importar_excel():
    # Si entramos por GET (solo abrimos la URL), mostramos el formulario HTML
    if request.method == 'GET':
        return render_template('importar.html')

    # Si entramos por POST (le dimos al botón de subir)
    if 'archivo' not in request.files:
        return jsonify({"error": "No se seleccionó ningún archivo"}), 400
    
    file = request.files['archivo']
    if file.filename == '':
        return jsonify({"error": "El archivo no tiene nombre"}), 400
        
    if file and file.filename.endswith(('.xls', '.xlsx')):
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath) # Guardamos el Excel temporalmente
        
        try:
            # Pandas lee el Excel en una sola línea de código
            df = pd.read_excel(filepath)
            
            productos_agregados = 0
            # Recorremos cada fila del Excel
            for index, row in df.iterrows():
                nuevo_producto = Producto(
                    nombre=str(row['Nombre']),
                    precio=float(row['Precio']),
                    stock=int(row['Stock'])
                )
                db.session.add(nuevo_producto)
                productos_agregados += 1
                
            db.session.commit() # Guardamos todo de golpe en la base de datos
            
            # Borramos el archivo temporal para no ocupar espacio
            os.remove(filepath)
            
            return jsonify({
                "estado": "éxito", 
                "mensaje": f"¡Magia pura! Se importaron {productos_agregados} productos a la base de datos."
            })
            
        except KeyError as e:
            db.session.rollback()
            return jsonify({"error": f"Falta una columna en el Excel. Revisa que exista: {str(e)}"}), 400
        except Exception as e:
            db.session.rollback()
            return jsonify({"error": f"Hubo un problema: {str(e)}"}), 500

# ==========================================
# GENERADOR DE CÓDIGOS QR
# ==========================================

@app.route('/qr/<codigo_uuid>')
def generar_imagen_qr(codigo_uuid):
    # Esta es la URL a la que irá el celular cuando escanee el QR. 
    # Usamos request.host_url para que tome automáticamente la IP actual (sin importar la red)
    enlace_producto = f"{request.host_url}producto/{codigo_uuid}"
    
    # Configuramos el diseño del QR
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=4,
    )
    qr.add_data(enlace_producto)
    qr.make(fit=True)
    
    img = qr.make_image(fill_color="black", back_color="white")
    
    # Guardamos la imagen en la memoria temporal (BytesIO) y la enviamos al navegador
    buffer = BytesIO()
    try:
        img.save(buffer, format="PNG")
    except TypeError:
        img.save(buffer)
    buffer.seek(0)
    
    return send_file(buffer, mimetype='image/png')


@app.route('/admin/qrs')
def ver_todos_los_qrs():
    # Traemos todos los productos activos de la base de datos
    productos = Producto.query.filter_by(activo=True).all()
    return render_template('lista_qrs.html', productos=productos)

# ==========================================
# VISTA MÓVIL Y CONTROL DE STOCK
# ==========================================

@app.route('/producto/<codigo_uuid>')
def vista_producto_movil(codigo_uuid):
    # Buscamos el producto. Si no existe o fue borrado, devuelve un error 404
    producto = Producto.query.filter_by(codigo_uuid=codigo_uuid, activo=True).first_or_404()
    return render_template('producto_movil.html', producto=producto)

@app.route('/producto/<codigo_uuid>/actualizar', methods=['POST'])
def actualizar_stock(codigo_uuid):
    producto = Producto.query.filter_by(codigo_uuid=codigo_uuid, activo=True).first_or_404()
    
    # Recibimos si el botón fue '+' o '-'
    datos = request.get_json()
    accion = datos.get('accion') 
    
    if accion == 'sumar':
        producto.stock += 1
        movimiento = Movimiento(producto_id=producto.id, tipo='ENTRADA', cantidad=1, stock_resultante=producto.stock)
    elif accion == 'restar':
        if producto.stock > 0:
            producto.stock -= 1
            movimiento = Movimiento(producto_id=producto.id, tipo='SALIDA', cantidad=1, stock_resultante=producto.stock)
        else:
            return jsonify({"error": "El stock no puede ser negativo"}), 400
    else:
        return jsonify({"error": "Acción inválida"}), 400
        
    db.session.add(movimiento)
    db.session.commit()
    
    # Devolvemos el nuevo stock para que la pantalla se actualice al instante
    return jsonify({"nuevo_stock": producto.stock})

# ==========================================
# CREACIÓN INDIVIDUAL DE PRODUCTOS
# ==========================================

@app.route('/admin/nuevo', methods=['GET', 'POST'])
def nuevo_producto():
    if request.method == 'GET':
        # Si entra normal, le mostramos el formulario limpio
        return render_template('nuevo.html')
    
    # Si le da al botón de guardar (POST)
    try:
        nombre_form = request.form.get('nombre')
        precio_form = float(request.form.get('precio'))
        stock_form = int(request.form.get('stock'))
        
        # Validaciones básicas
        if not nombre_form or precio_form < 0 or stock_form < 0:
            return "Datos inválidos. Revisa el precio o el stock.", 400
            
        # Manejo de la imagen
        imagen_filename = 'default.png'
        if 'imagen' in request.files:
            file = request.files['imagen']
            if file and file.filename != '':
                ext = file.filename.rsplit('.', 1)[-1].lower()
                filename = secure_filename(f"{uuid.uuid4().hex[:8]}.{ext}")
                filepath = os.path.join('static', 'img', 'productos', filename)
                
                try:
                    img = Image.open(file)
                    if img.mode in ("RGBA", "P"):
                        img = img.convert("RGB")
                    
                    max_width = 500
                    if img.width > max_width:
                        ratio = max_width / float(img.width)
                        new_height = int((float(img.height) * float(ratio)))
                        img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)
                    
                    img.save(filepath, optimize=True, quality=85)
                    imagen_filename = filename
                except Exception as e:
                    print("Error procesando imagen:", e)
                    pass
            
        # Creamos el nuevo producto (el UUID se genera automáticamente)
        nuevo = Producto(
            nombre=nombre_form,
            precio=precio_form,
            stock=stock_form,
            imagen=imagen_filename
        )
        
        db.session.add(nuevo)
        db.session.commit()
        
        # Al guardar con éxito, lo redirigimos a la pantalla de los QR 
        # para que pueda imprimir el código de su nuevo producto de inmediato
        return redirect(url_for('ver_todos_los_qrs'))
        
    except Exception as e:
        db.session.rollback()
        return f"Hubo un error al guardar el producto: {str(e)}", 500

# ==========================================
# EDICIÓN DE PRODUCTOS
# ==========================================

@app.route('/admin/editar/<codigo_uuid>', methods=['GET', 'POST'])
def editar_producto(codigo_uuid):
    producto = Producto.query.filter_by(codigo_uuid=codigo_uuid, activo=True).first_or_404()
    
    if request.method == 'GET':
        return render_template('editar.html', producto=producto)
        
    try:
        producto.nombre = request.form.get('nombre')
        producto.precio = float(request.form.get('precio'))
        producto.stock = int(request.form.get('stock'))
        
        if 'imagen' in request.files:
            file = request.files['imagen']
            if file and file.filename != '':
                ext = file.filename.rsplit('.', 1)[-1].lower()
                filename = secure_filename(f"{uuid.uuid4().hex[:8]}.{ext}")
                filepath = os.path.join('static', 'img', 'productos', filename)
                try:
                    img = Image.open(file)
                    if img.mode in ("RGBA", "P"):
                        img = img.convert("RGB")
                    max_width = 500
                    if img.width > max_width:
                        ratio = max_width / float(img.width)
                        new_height = int((float(img.height) * float(ratio)))
                        img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)
                    img.save(filepath, optimize=True, quality=85)
                    producto.imagen = filename
                except Exception as e:
                    print("Error procesando imagen:", e)
                    
        movimiento = Movimiento(producto_id=producto.id, tipo='EDICION', cantidad=0, stock_resultante=producto.stock)
        db.session.add(movimiento)
        db.session.commit()
        return redirect(url_for('ver_todos_los_qrs'))
        
    except Exception as e:
        db.session.rollback()
        return f"Hubo un error al actualizar el producto: {str(e)}", 500

@app.route('/admin/eliminar/<codigo_uuid>', methods=['POST'])
def eliminar_producto(codigo_uuid):
    producto = Producto.query.filter_by(codigo_uuid=codigo_uuid, activo=True).first_or_404()
    try:
        producto.activo = False
        movimiento = Movimiento(producto_id=producto.id, tipo='ELIMINADO', cantidad=0, stock_resultante=producto.stock)
        db.session.add(movimiento)
        db.session.commit()
        return redirect(url_for('ver_todos_los_qrs'))
    except Exception as e:
        db.session.rollback()
        return f"Hubo un error al eliminar el producto: {str(e)}", 500

# ==========================================
# VISOR DE HISTORIAL (AUDITORÍA)
# ==========================================

@app.route('/admin/historial')
def ver_historial():
    # Traemos todos los movimientos ordenados por ID descendente para que el último siempre esté arriba,
    # incluso si hubo problemas con la zona horaria anteriormente.
    movimientos = Movimiento.query.order_by(Movimiento.id.desc()).all()
    return render_template('historial.html', movimientos=movimientos)

# ==========================================
# RESPALDO Y COPIA DE SEGURIDAD (EXCEL)
# ==========================================

@app.route('/admin/exportar')
def exportar_inventario_excel():
    try:
        # Traemos solo los productos activos para el respaldo básico
        productos = Producto.query.filter_by(activo=True).all()
        
        # Estructuramos los datos en una lista de diccionarios
        datos_respaldo = []
        for p in productos:
            datos_respaldo.append({
                'ID Interno': p.id,
                'Nombre del Producto': p.nombre,
                'Precio (COP)': p.precio,
                'Stock Actual': p.stock,
                'Código Único (UUID)': p.codigo_uuid
            })
        
        # Convertimos la lista en un DataFrame de Pandas
        df = pd.DataFrame(datos_respaldo)
        
        # Creamos un buffer en memoria para el archivo Excel
        buffer = io.BytesIO()
        
        # Escribimos el Excel usando openpyxl dentro del buffer
        with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='Inventario Real')
        
        # Reposicionamos el puntero del buffer al inicio
        buffer.seek(0)
        
        # Generamos un nombre dinámico con la fecha del día
        fecha_hoy = datetime.now().strftime('%Y-%m-%d')
        nombre_archivo = f"respaldo_talabarteria_{fecha_hoy}.xlsx"
        
        # Enviamos el archivo directamente para su descarga en el navegador
        return send_file(
            buffer,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name=nombre_archivo
        )
        
    except Exception as e:
        return f"Error al generar la copia de seguridad: {str(e)}", 500

if __name__ == '__main__':
    # Esto crea el archivo de la base de datos la primera vez que ejecutas el código
    with app.app_context():
        db.create_all()
    # Arrancamos el servidor en modo desarrollo
    app.run(debug=True, host='0.0.0.0', port=5000)
