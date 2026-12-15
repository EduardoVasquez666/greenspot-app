import os
import sqlite3
from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_NAME = os.environ.get("DATABASE_PATH", os.path.join(BASE_DIR, "greenspot.db"))


def get_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS usuarios (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre TEXT NOT NULL,
        usuario TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        rol TEXT NOT NULL CHECK(rol IN ('operario', 'jefe_planta'))
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS recepciones_bins (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        codigo_bin TEXT NOT NULL UNIQUE,
        proveedor TEXT NOT NULL,
        tipo_material TEXT NOT NULL,
        peso_bruto REAL NOT NULL,
        tara REAL NOT NULL DEFAULT 0.0,
        peso_neto REAL NOT NULL,
        estado TEXT NOT NULL DEFAULT 'DISPONIBLE' CHECK(estado IN ('DISPONIBLE', 'CONSUMIDO', 'RECHAZADO')),
        creado_en TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS corridas_extrusion (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        codigo_corrida TEXT NOT NULL UNIQUE,
        bin_id INTEGER,
        kilos_entrada REAL NOT NULL,
        kilos_pellet REAL NOT NULL,
        porcentaje_merma REAL NOT NULL,
        alerta_merma INTEGER NOT NULL DEFAULT 0,
        causal_tecnica TEXT,
        creado_en TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
        FOREIGN KEY (bin_id) REFERENCES recepciones_bins(id)
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS logs_auditoria (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id INTEGER,
        accion TEXT NOT NULL,
        detalle TEXT NOT NULL,
        usuario_rol TEXT NOT NULL,
        fecha_hora TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
        FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
    );
    """)

    # Indices para acelerar busquedas y reportes por codigo o fecha
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_bins_codigo ON recepciones_bins(codigo_bin);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_bins_creado ON recepciones_bins(creado_en);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_corridas_codigo ON corridas_extrusion(codigo_corrida);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_corridas_alerta ON corridas_extrusion(alerta_merma);")

    # Usuarios iniciales de prueba si la tabla esta vacia
    cursor.execute("SELECT COUNT(*) AS total FROM usuarios;")
    if cursor.fetchone()["total"] == 0:
        usuarios_iniciales = [
            ("Operador Planta", "operario", generate_password_hash("1234"), "operario"),
            ("Jefe de Planta", "jefe", generate_password_hash("admin123"), "jefe_planta"),
        ]
        cursor.executemany(
            "INSERT INTO usuarios (nombre, usuario, password_hash, rol) VALUES (?, ?, ?, ?);",
            usuarios_iniciales,
        )

    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()
    print(f"Base de datos '{DB_NAME}' inicializada correctamente.")