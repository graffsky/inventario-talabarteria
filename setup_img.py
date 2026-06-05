import os
import sqlite3
from PIL import Image, ImageDraw

# 1. Alter database
conn = sqlite3.connect('instance/inventario.db')
c = conn.cursor()
try:
    c.execute("ALTER TABLE producto ADD COLUMN imagen VARCHAR(255) DEFAULT 'default.png'")
    conn.commit()
    print('Columna agregada')
except Exception as e:
    print('Error o ya existía:', e)
conn.close()

# 2. Create directories
os.makedirs('static/img/productos', exist_ok=True)

# 3. Generate default.png placeholder
img = Image.new('RGB', (400, 400), color=(230, 230, 230))
d = ImageDraw.Draw(img)
# Simple cross to indicate placeholder
d.line([(0,0), (400,400)], fill=(180, 180, 180), width=5)
d.line([(0,400), (400,0)], fill=(180, 180, 180), width=5)
d.text((160, 350), "Sin Imagen", fill=(100, 100, 100))
img.save('static/img/productos/default.png')
print('Imagen default generada.')
