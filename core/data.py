"""Demo corpus, inventory, and preference validation."""
import json
import sqlite3
import unicodedata
from pathlib import Path

CATALOG_PATH = Path(__file__).resolve().parent.parent / "data" / "catalog.json"
INITIAL_REQUEST = dict(evento="casamiento de noche", estacion="verano", propias="pantalón negro",
                       talle=50, presupuesto=280000, camisa="M")
FIELDS = {k: type(v) for k, v in INITIAL_REQUEST.items()} | {"color": str}


def normalize(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.lower())
                   if not unicodedata.combining(c))


def open_catalog():
    data = json.loads(CATALOG_PATH.read_text())
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE producto(id TEXT PRIMARY KEY, nombre TEXT, precio INTEGER,
                              color TEXT, ocasion REAL, temporada REAL, combina REAL);
        CREATE TABLE stock(id TEXT, talle TEXT, unidades INTEGER, PRIMARY KEY(id,talle));
        CREATE VIRTUAL TABLE fichas USING fts5(id UNINDEXED, texto);
        CREATE VIRTUAL TABLE guias USING fts5(id UNINDEXED, texto);
    """)
    for product in data["sacos"] + data["camisas"]:
        features = product.get("f", {})
        db.execute("INSERT INTO producto VALUES(?,?,?,?,?,?,?)",
                   (product["id"], product["n"], product["price"], product.get("col"),
                    features.get("ocasion"), features.get("temporada"), features.get("combina")))
        db.executemany("INSERT INTO stock VALUES(?,?,?)",
                       [(product["id"], size, units) for size, units in product["stock"].items()])
        db.execute("INSERT INTO fichas VALUES(?,?)", (product["id"], product["n"]))
    db.executemany("INSERT INTO guias VALUES(?,?)", data["guias"].items())
    return db


def update_request(state, changes):
    if not isinstance(changes, dict):
        raise ValueError("Se esperaba un objeto con campos.")
    for key, value in changes.items():
        if key not in FIELDS or (value is not None and
                (type(value) is not FIELDS[key] or (isinstance(value, int) and (value < 0 or (key == "talle" and value == 0)))
                 or (isinstance(value, str) and not value.strip()))):
            raise ValueError(f"Valor inválido para {key}.")
    return {key: value for key, value in (state | changes).items() if value is not None}
