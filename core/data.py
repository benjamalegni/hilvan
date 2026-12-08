"""Demo corpus, inventory, and preference validation."""
import json
import sqlite3
import unicodedata
from pathlib import Path

CATALOG_PATH = Path(__file__).resolve().parent.parent / "data" / "catalog.json"
SOURCES_PATH = CATALOG_PATH.with_name("sources.json")
INITIAL_REQUEST = dict(evento="casamiento de noche", estacion="verano", propias="pantalón negro",
                       talle=50, presupuesto=280000, camisa="M")
FIELDS = {k: type(v) for k, v in INITIAL_REQUEST.items()} | {"color": str, "estilo": str}


def normalize(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.lower())
                   if not unicodedata.combining(c))


def open_catalog():
    data = json.loads(CATALOG_PATH.read_text())
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE producto(id TEXT PRIMARY KEY, nombre TEXT, precio INTEGER,
                              color TEXT);
        CREATE TABLE stock(id TEXT, talle TEXT, unidades INTEGER, PRIMARY KEY(id,talle));
        CREATE VIRTUAL TABLE fichas USING fts5(id UNINDEXED, texto);
        CREATE TABLE guia(id TEXT PRIMARY KEY, campo TEXT, nombre TEXT, texto TEXT, terminos_busqueda TEXT, bono_lino REAL);
        CREATE TABLE alias_guia(id TEXT, alias TEXT);
        CREATE TABLE afinidad(id TEXT, producto TEXT, valor REAL, PRIMARY KEY(id,producto));
    """)
    for product in data["sacos"] + data["camisas"]:
        db.execute("INSERT INTO producto VALUES(?,?,?,?)",
                   (product["id"], product["n"], product["price"], product.get("col")))
        db.executemany("INSERT INTO stock VALUES(?,?,?)",
                       [(product["id"], size, units) for size, units in product["stock"].items()])
        db.execute("INSERT INTO fichas VALUES(?,?)", (product["id"], product["n"]))
    for guide in json.loads(SOURCES_PATH.read_text()):
        source = guide["id"]
        db.execute("INSERT INTO guia VALUES(?,?,?,?,?,?)",
                   (source, guide["campo"], guide["nombre"], guide["texto"],
                    guide.get("terminos_busqueda", ""), guide.get("bono_camisa_lino", 0)))
        db.executemany("INSERT INTO alias_guia VALUES(?,?)",
                       [(source, normalize(alias)) for alias in guide["coincidencias"]])
        db.executemany("INSERT INTO afinidad VALUES(?,?,?)",
                       [(source, sku, value) for sku, value in guide["afinidades"].items()])
    return db


def update_request(state, changes):
    if not isinstance(changes, dict):
        raise ValueError("Se esperaba un objeto con campos.")
    for key, value in changes.items():
        if key not in FIELDS or (value is not None and
                (type(value) is not FIELDS[key] or (isinstance(value, int) and (value < 0 or (key == "talle" and value == 0)))
                 or (isinstance(value, str) and not value.strip()))):
            raise ValueError(f"Valor inválido para {key}.")
    if "evento" in changes and changes["evento"] != state.get("evento"):
        state = {key: value for key, value in state.items() if key != "estilo"}
    return {key: value for key, value in (state | changes).items() if value is not None}
