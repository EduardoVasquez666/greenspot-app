import csv
import io
import os
from datetime import datetime
from functools import wraps
from flask import Flask, jsonify, make_response, render_template, request, session
from werkzeug.security import check_password_hash
from database import get_connection, init_db

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "greenspot-clave-sencilla-proyecto")

init_db()


def login_requerido(f):
    @wraps(f)
    def decorada(*args, **kwargs):
        if not session.get("rol"):
            return jsonify({"ok": False, "error": "Debes iniciar sesión primero."}), 401
        return f(*args, **kwargs)
    return decorada


def rol_requerido(*roles_permitidos):
    def decorador(f):
        @wraps(f)
        def decorada(*args, **kwargs):
            rol_actual = session.get("rol")
            if not rol_actual:
                return jsonify({"ok": False, "error": "Debes iniciar sesión primero."}), 401
            if rol_actual not in roles_permitidos:
                return jsonify({
                    "ok": False,
                    "error": f"Acción restringida para el rol '{rol_actual}'. Se requiere: {', '.join(roles_permitidos)}.",
                }), 403
            return f(*args, **kwargs)
        return decorada
    return decorador


def registrar_log(conn, accion, detalle, rol, usuario_id=None):
    conn.execute(
        "INSERT INTO logs_auditoria (usuario_id, accion, detalle, usuario_rol) VALUES (?, ?, ?, ?);",
        (usuario_id, accion, detalle, rol),
    )


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/estado")
def estado():
    return jsonify({
        "usuario": session.get("usuario"),
        "nombre": session.get("nombre"),
        "rol": session.get("rol"),
    })


@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json() or {}
    usuario_input = (data.get("usuario") or "").strip()
    password_input = data.get("password") or ""

    if not usuario_input or not password_input:
        return jsonify({"ok": False, "error": "Ingresa usuario y contraseña."}), 400

    conn = get_connection()
    user = conn.execute(
        "SELECT * FROM usuarios WHERE usuario = ?;", (usuario_input,)
    ).fetchone()

    if not user or not check_password_hash(user["password_hash"], password_input):
        conn.close()
        return jsonify({"ok": False, "error": "Usuario o contraseña incorrectos."}), 401

    session["usuario_id"] = user["id"]
    session["usuario"] = user["usuario"]
    session["nombre"] = user["nombre"]
    session["rol"] = user["rol"]

    registrar_log(
        conn,
        "LOGIN",
        f"Inicio de sesión de {user['usuario']} ({user['rol']}).",
        user["rol"],
        user["id"],
    )
    conn.commit()
    conn.close()

    return jsonify({
        "ok": True,
        "usuario": user["usuario"],
        "nombre": user["nombre"],
        "rol": user["rol"],
    })


@app.route("/api/logout", methods=["POST"])
def logout():
    rol = session.get("rol") or "invitado"
    usuario = session.get("usuario") or "desconocido"
    usuario_id = session.get("usuario_id")
    conn = get_connection()
    registrar_log(conn, "LOGOUT", f"Cierre de sesión de {usuario}.", rol, usuario_id)
    conn.commit()
    conn.close()
    session.clear()
    return jsonify({"ok": True})


@app.route("/api/bins", methods=["GET", "POST"])
@login_requerido
def bins():
    conn = get_connection()

    if request.method == "POST":
        data = request.get_json() or {}
        proveedor = (data.get("proveedor") or "").strip()
        tipo_material = (data.get("tipo_material") or "").strip()

        try:
            peso_bruto = float(data.get("peso_bruto", 0))
            tara = float(data.get("tara", 0))
        except (ValueError, TypeError):
            conn.close()
            return jsonify({"ok": False, "error": "Los pesos deben ser números válidos."}), 400

        if not proveedor or not tipo_material:
            conn.close()
            return jsonify({"ok": False, "error": "Proveedor y tipo de material son obligatorios."}), 400

        if peso_bruto <= 0 or tara < 0 or peso_bruto <= tara:
            conn.close()
            return jsonify({
                "ok": False,
                "error": "El peso bruto debe ser mayor que 0 y mayor que la tara.",
            }), 400

        peso_neto = round(peso_bruto - tara, 2)
        codigo_bin = f"BIN-{datetime.now().strftime('%Y%m%d-%H%M%S-%f')[:19]}"

        conn.execute(
            """
            INSERT INTO recepciones_bins
                (codigo_bin, proveedor, tipo_material, peso_bruto, tara, peso_neto, estado)
            VALUES (?, ?, ?, ?, ?, ?, 'DISPONIBLE');
            """,
            (codigo_bin, proveedor, tipo_material, peso_bruto, tara, peso_neto),
        )
        registrar_log(
            conn,
            "REGISTRO_BIN",
            f"Creado {codigo_bin} ({tipo_material}, neto {peso_neto} kg).",
            session["rol"],
            session.get("usuario_id"),
        )
        conn.commit()
        conn.close()
        return jsonify({"ok": True, "codigo_bin": codigo_bin, "peso_neto": peso_neto}), 201

    filas = conn.execute(
        "SELECT * FROM recepciones_bins ORDER BY id DESC LIMIT 30;"
    ).fetchall()
    conn.close()
    return jsonify([dict(f) for f in filas])


@app.route("/api/bins/<int:bin_id>/estado", methods=["PATCH"])
@rol_requerido("jefe_planta")
def actualizar_estado_bin(bin_id):
    data = request.get_json() or {}
    nuevo_estado = (data.get("estado") or "").strip().upper()
    if nuevo_estado not in ("DISPONIBLE", "CONSUMIDO", "RECHAZADO"):
        return jsonify({"ok": False, "error": "Estado de bin no válido."}), 400

    conn = get_connection()
    bin_row = conn.execute("SELECT * FROM recepciones_bins WHERE id = ?;", (bin_id,)).fetchone()
    if not bin_row:
        conn.close()
        return jsonify({"ok": False, "error": "Bin no encontrado."}), 404

    conn.execute(
        "UPDATE recepciones_bins SET estado = ? WHERE id = ?;",
        (nuevo_estado, bin_id),
    )
    registrar_log(
        conn,
        "CAMBIO_ESTADO_BIN",
        f"{bin_row['codigo_bin']} cambió a {nuevo_estado}.",
        session["rol"],
        session.get("usuario_id"),
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "estado": nuevo_estado})


@app.route("/api/corridas", methods=["GET", "POST"])
@login_requerido
def corridas():
    conn = get_connection()

    if request.method == "POST":
        data = request.get_json() or {}
        causal = (data.get("causal_tecnica") or "").strip()
        bin_id_raw = data.get("bin_id")
        bin_id = None

        if bin_id_raw not in (None, "", "null"):
            try:
                bin_id = int(bin_id_raw)
            except (ValueError, TypeError):
                conn.close()
                return jsonify({"ok": False, "error": "ID de bin no válido."}), 400
            existe_bin = conn.execute("SELECT id FROM recepciones_bins WHERE id = ?;", (bin_id,)).fetchone()
            if not existe_bin:
                conn.close()
                return jsonify({"ok": False, "error": "El bin seleccionado no existe."}), 400

        try:
            kilos_entrada = float(data.get("kilos_entrada", 0))
            kilos_pellet = float(data.get("kilos_pellet", 0))
        except (ValueError, TypeError):
            conn.close()
            return jsonify({"ok": False, "error": "Los kilos ingresados deben ser números válidos."}), 400

        if kilos_entrada <= 0 or kilos_pellet < 0 or kilos_pellet > kilos_entrada:
            conn.close()
            return jsonify({
                "ok": False,
                "error": "Revisa los kilos: entrada > 0, pellet >= 0 y pellet no mayor que la entrada.",
            }), 400

        porcentaje_merma = round(((kilos_entrada - kilos_pellet) / kilos_entrada) * 100, 2)
        alerta = 1 if porcentaje_merma > 8.0 else 0

        if alerta == 1 and not causal:
            conn.close()
            return jsonify({
                "ok": False,
                "error": f"Merma de {porcentaje_merma}% supera el 8%: debes ingresar una causal técnica.",
            }), 400

        codigo_corrida = f"CORR-{datetime.now().strftime('%Y%m%d-%H%M%S-%f')[:19]}"
        conn.execute(
            """
            INSERT INTO corridas_extrusion
                (codigo_corrida, bin_id, kilos_entrada, kilos_pellet, porcentaje_merma, alerta_merma, causal_tecnica)
            VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            (
                codigo_corrida,
                bin_id,
                kilos_entrada,
                kilos_pellet,
                porcentaje_merma,
                alerta,
                causal if causal else None,
            ),
        )
        registrar_log(
            conn,
            "REGISTRO_CORRIDA",
            f"Corrida {codigo_corrida}: entrada {kilos_entrada} kg, pellet {kilos_pellet} kg, merma {porcentaje_merma}%.",
            session["rol"],
            session.get("usuario_id"),
        )
        conn.commit()
        conn.close()
        return jsonify({
            "ok": True,
            "codigo_corrida": codigo_corrida,
            "porcentaje_merma": porcentaje_merma,
            "alerta_merma": alerta,
        }), 201

    filas = conn.execute(
        """
        SELECT c.*, b.codigo_bin
        FROM corridas_extrusion c
        LEFT JOIN recepciones_bins b ON c.bin_id = b.id
        ORDER BY c.id DESC LIMIT 30;
        """
    ).fetchall()
    conn.close()
    return jsonify([dict(f) for f in filas])


@app.route("/api/resumen")
@login_requerido
def resumen():
    conn = get_connection()
    total_bins = conn.execute("SELECT COUNT(*) AS n, COALESCE(SUM(peso_neto), 0) AS neto FROM recepciones_bins;").fetchone()
    total_corridas = conn.execute(
        """
        SELECT
            COUNT(*) AS n,
            COALESCE(SUM(kilos_entrada), 0) AS entrada,
            COALESCE(SUM(kilos_pellet), 0) AS pellet,
            COALESCE(SUM(CASE WHEN alerta_merma = 1 THEN 1 ELSE 0 END), 0) AS alertas
        FROM corridas_extrusion;
        """
    ).fetchone()
    conn.close()

    return jsonify({
        "total_bins": total_bins["n"],
        "kilos_netos_bins": round(float(total_bins["neto"]), 2),
        "total_corridas": total_corridas["n"],
        "kilos_entrada_total": round(float(total_corridas["entrada"]), 2),
        "kilos_pellet_total": round(float(total_corridas["pellet"]), 2),
        "corridas_alerta": total_corridas["alertas"],
    })


@app.route("/api/auditoria")
@rol_requerido("jefe_planta")
def auditoria():
    conn = get_connection()
    logs = conn.execute(
        "SELECT id, accion, detalle, usuario_rol, fecha_hora FROM logs_auditoria ORDER BY id DESC LIMIT 20;"
    ).fetchall()
    alertas = conn.execute(
        """
        SELECT codigo_corrida, kilos_entrada, kilos_pellet, porcentaje_merma, causal_tecnica, creado_en
        FROM corridas_extrusion
        WHERE alerta_merma = 1
        ORDER BY id DESC LIMIT 20;
        """
    ).fetchall()
    conn.close()
    return jsonify({
        "logs": [dict(l) for l in logs],
        "alertas": [dict(a) for a in alertas],
    })


@app.route("/api/reporte-csv")
@login_requerido
def reporte_csv():
    conn = get_connection()
    filas = conn.execute(
        """
        SELECT c.codigo_corrida, b.codigo_bin, c.kilos_entrada, c.kilos_pellet,
               c.porcentaje_merma, c.alerta_merma, c.causal_tecnica, c.creado_en
        FROM corridas_extrusion c
        LEFT JOIN recepciones_bins b ON c.bin_id = b.id
        ORDER BY c.id DESC;
        """
    ).fetchall()
    conn.close()

    salida = io.StringIO()
    writer = csv.writer(salida, delimiter=";")
    writer.writerow([
        "Codigo Corrida",
        "Codigo Bin",
        "Kilos Entrada (kg)",
        "Kilos Pellet (kg)",
        "Merma (%)",
        "Supera 8%",
        "Causal Tecnica",
        "Fecha Hora",
    ])
    for f in filas:
        writer.writerow([
            f["codigo_corrida"],
            f["codigo_bin"] or "",
            f["kilos_entrada"],
            f["kilos_pellet"],
            f["porcentaje_merma"],
            "SI" if f["alerta_merma"] else "NO",
            f["causal_tecnica"] or "",
            f["creado_en"],
        ])

    respuesta = make_response(salida.getvalue())
    respuesta.headers["Content-Type"] = "text/csv; charset=utf-8"
    respuesta.headers["Content-Disposition"] = "attachment; filename=reporte_mermas_greenspot.csv"
    return respuesta


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug_mode = os.environ.get("FLASK_DEBUG", "1") == "1"
    app.run(host="0.0.0.0", port=port, debug=debug_mode)