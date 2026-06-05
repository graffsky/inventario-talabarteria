import sqlite3
conn = sqlite3.connect('instance/inventario.db')
c = conn.cursor()
try:
    c.execute("ALTER TABLE movimiento ADD COLUMN stock_resultante INTEGER")
    conn.commit()
    print('Columna stock_resultante agregada a movimiento')
except Exception as e:
    print('Error o ya existía:', e)
conn.close()
