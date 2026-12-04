import os
from waitress import serve
from app import app

if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    print("Iniciando servidor en http://0.0.0.0:5000 ...")
    serve(app, host="0.0.0.0", port=5000, threads=4)