"""Probador Hilván. Ejecutar con --demo, --campos o --modelo NOMBRE."""
import argparse
import json
import sqlite3
import sys
import unicodedata
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

RUTA = Path(__file__).with_name("catalogo.json")
INICIO = dict(evento="casamiento de noche", estacion="verano", propias="pantalón negro",
              talle=50, presupuesto=280000, camisa="M")
CAMPOS = {k: type(v) for k, v in INICIO.items()} | {"color": str}


def normalizar(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower())
                   if not unicodedata.combining(c))


def catalogo():
    datos = json.loads(RUTA.read_text())
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE producto(id TEXT PRIMARY KEY, nombre TEXT, precio INTEGER,
                              color TEXT, ocasion REAL, temporada REAL, combina REAL);
        CREATE TABLE stock(id TEXT, talle TEXT, unidades INTEGER, PRIMARY KEY(id,talle));
        CREATE VIRTUAL TABLE fichas USING fts5(id UNINDEXED, texto);
        CREATE VIRTUAL TABLE guias USING fts5(id UNINDEXED, texto);
    """)
    for p in datos["sacos"] + datos["camisas"]:
        f = p.get("f", {})
        db.execute("INSERT INTO producto VALUES(?,?,?,?,?,?,?)",
                   (p["id"], p["n"], p["price"], p.get("col"), f.get("ocasion"),
                    f.get("temporada"), f.get("combina")))
        db.executemany("INSERT INTO stock VALUES(?,?,?)",
                       [(p["id"], t, n) for t, n in p["stock"].items()])
        db.execute("INSERT INTO fichas VALUES(?,?)", (p["id"], p["n"]))
    db.executemany("INSERT INTO guias VALUES(?,?)", datos["guias"].items())
    return db


def actualizar(estado, cambios):
    if not isinstance(cambios, dict):
        raise ValueError("Se esperaba un objeto con campos.")
    for k, v in cambios.items():
        if k not in CAMPOS or (v is not None and
                (type(v) is not CAMPOS[k] or (isinstance(v, int) and v <= 0)
                 or (isinstance(v, str) and not v.strip()))):
            raise ValueError(f"Valor inválido para {k}.")
    return {k: v for k, v in (estado | cambios).items() if v is not None}


def recomendar(db, estado, vistos=()):
    for campo in ("evento", "estacion", "propias", "talle", "presupuesto"):
        if campo not in estado:
            return {"accion": "preguntar", "campo": campo}
    # El corpus sólo establece criterios de compatibilidad para este escenario.
    evento = normalizar(estado["evento"])
    if not ("casamiento" in evento or "boda" in evento) or "noche" not in evento or (
            normalizar(estado["estacion"]) != "verano"):
        return {"accion": "sin evidencia", "detalle": "Las guías cubren bodas de noche en verano."}
    propias = normalizar(estado["propias"])
    pantalon_negro = "pantalon" in propias and "negro" in propias
    color = normalizar(estado.get("color", ""))
    tokens = ["casamiento", "verano"] + (["pantalon", "negro"] if pantalon_negro else [])
    guias = [dict(r) for r in db.execute(
        "SELECT id,texto FROM guias WHERE guias MATCH ? ORDER BY rank",
        (" OR ".join(tokens),))]
    # Recuperar fichas por categoría y consultar inventario por ID y talle.
    def disponibles(categoria, talle):
        return db.execute("""
            SELECT p.*,s.unidades,s.talle FROM fichas
            JOIN producto p ON p.id=fichas.id JOIN stock s ON s.id=p.id
            WHERE fichas MATCH ? AND s.talle=? AND s.unidades>0 ORDER BY p.id
        """, (categoria, str(talle))).fetchall()

    sacos = [s for s in disponibles("saco", estado["talle"])
             if s["ocasion"] >= .5 and s["temporada"] >= .5]
    if not sacos:
        return {"accion": "aclarar", "campo": "talle", "detalle": f"No hay sacos para esta ocasión en talle {estado['talle']}. ¿Podés usar otro talle?"}
    if color:
        sacos = [s for s in sacos if normalizar(s["color"]) in color.split()]
        if not sacos:
            return {"accion": "aclarar", "campo": "color", "detalle": f"No hay sacos en {color} para tu talle y ocasión. ¿Qué otro color aceptarías?"}
    camisas = disponibles("camisa", estado["camisa"].upper()) if "camisa" in estado else [None]
    if not camisas:
        return {"accion": "aclarar", "campo": "camisa", "detalle": f"No hay camisas en talle {estado['camisa']}. ¿Querés usar una propia o probar otro talle de camisa?"}
    opciones = [(s, c, s["precio"] + (c["precio"] if c else 0)) for s in sacos for c in camisas]
    viables = [op for op in opciones if op[2] <= estado["presupuesto"]]
    if not viables:
        minimo = min(op[2] for op in opciones)
        return {"accion": "aclarar", "minimo": minimo,
                "detalle": f"El presupuesto no alcanza. ¿Podés subirlo a ${minimo}?"}
    viables = [op for op in viables if op[0]["id"] not in vistos]
    if not viables:
        return {"accion": "aclarar", "campo": "alternativa", "detalle": "Ya viste todos los sacos compatibles. ¿Querés cambiar alguna preferencia?"}

    def afinidad(op):
        s, c, _ = op
        return (s["ocasion"] + s["temporada"] + (s["combina"] if pantalon_negro else 0),
                "lino" in c["nombre"] if c else False)
    saco, camisa, total = max(viables, key=afinidad)
    campos = ("id", "nombre", "precio", "talle", "unidades")
    return {"accion": "recomendar", "propias": estado["propias"], "total": total,
            "catalogo": [{k: p[k] for k in campos} for p in (saco, camisa) if p],
            "criterio": "Afinidad con boda nocturna y verano" +
                        (" y con el pantalón negro declarado." if pantalon_negro else "."),
            "guias": guias}


MODELO = "qwen2.5:3b"


def interpretar(modelo, estado, mensaje, anterior=None):
    propiedades = {k: {"type": ["integer" if t is int else "string", "null"]}
                   for k, t in CAMPOS.items()}
    propiedades["alternativa"] = {"type": "boolean"}
    propiedades["quitar"] = {"type": "array", "items": {"enum": list(CAMPOS)}}
    esquema = {"type": "object", "properties": propiedades, "required": list(propiedades),
               "additionalProperties": False}
    sistema = ("Extraés información de UN mensaje de un comprador argentino. Completá cada campo. "
               "Si el mensaje no lo menciona poné null. Nunca inventes números. Para evento incluí "
               "el momento del día. Para propias copiá las prendas que ya tiene. talle es sólo del "
               "saco. camisa es el talle de camisa que quiere comprar. alternativa es true sólo "
               "si solicita otra opción. quitar enumera condiciones que explícitamente cancela. "
               "Ejemplo: ‘Boda de noche en enero, llevo mi pantalón azul; saco 48 hasta $170.000’ "
               '=> {"evento":"boda de noche","estacion":"verano","propias":"pantalón azul",'
               '"talle":48,"presupuesto":170000,"camisa":null,"color":null,"alternativa":false,"quitar":[]}. '
               "Ante un cambio aislado, devolvé null en todos los campos ajenos al cambio.")
    contexto = {"preferencias_previas": estado, "campo_preguntado": (anterior or {}).get("campo")}
    cuerpo = {"model": modelo, "stream": False, "format": esquema, "options": {"temperature": 0, "seed": 42},
              "messages": [{"role": "system", "content": sistema + " Contexto: " + json.dumps(contexto, ensure_ascii=False)},
                           {"role": "user", "content": mensaje}]}
    req = Request("http://127.0.0.1:11434/api/chat", json.dumps(cuerpo).encode(),
                  {"Content-Type": "application/json"})
    with urlopen(req, timeout=120) as resp:
        datos = json.loads(json.load(resp)["message"]["content"])
    quitar = datos.pop("quitar")
    cambios = {k: v for k, v in datos.items() if v is not None}
    # Un color mencionado sólo dentro de la prenda propia no restringe el saco.
    color = normalizar(cambios.get("color", ""))
    propias = normalizar(cambios.get("propias", estado.get("propias", "")))
    if color and propias and color in propias:
        resto = normalizar(mensaje).replace(propias, "")
        if color not in resto:
            cambios.pop("color")
    return cambios | dict.fromkeys(quitar)


def resolver_turno(db, estado, vistos, cambios):
    campos = dict(cambios)
    alternativa = campos.pop("alternativa", False)
    if type(alternativa) is not bool:
        raise ValueError("La intención de alternativa debe ser booleana.")
    nuevo = actualizar(estado, campos)
    historial = list(vistos) if nuevo == estado else []
    salida = recomendar(db, nuevo, historial if alternativa else ())
    if salida["accion"] == "recomendar":
        producto = salida["catalogo"][0]["id"]
        if producto not in historial:
            historial.append(producto)
    return nuevo, historial, salida


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modo = parser.add_mutually_exclusive_group(required=True)
    modo.add_argument("--modelo", help="Modelo local servido por Ollama")
    modo.add_argument("--campos", action="store_true", help="Un objeto JSON por turno")
    modo.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    db = catalogo()
    estado = {}
    vistos, salida = [], None
    turnos = ([json.dumps(p) for p in (INICIO, {"color": "verde"}, {"presupuesto": 230000},
                                       {"presupuesto": 120000})] if args.demo else sys.stdin)
    for turno in turnos:
        try:
            cambios = interpretar(args.modelo, estado, turno, salida) if args.modelo else json.loads(turno)
            estado, vistos, salida = resolver_turno(db, estado, vistos, cambios)
            print(json.dumps(salida, ensure_ascii=False, indent=2))
        except (ValueError, KeyError, URLError, TimeoutError) as error:
            print(f"No se procesó el turno: {error}", file=sys.stderr)


if __name__ == "__main__":
    main()
