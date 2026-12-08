"""Ejecutar desde cualquier directorio. Imprime la evidencia en JSON."""
import json
from asistente import INICIO, actualizar, catalogo, recomendar

CASOS = [
    ("Primer candidato agotado", [INICIO], {"accion": "recomendar", "total": 253400,
     "ids": ["SAC-0388", "CAM-1102"]}),
    ("Falta talle", [INICIO | {"talle": None}], {"accion": "preguntar", "campo": "talle"}),
    ("Fuera del corpus", [INICIO | {"evento": "excursión de montaña"}], {"accion": "sin evidencia"}),
    ("Presupuesto insuficiente", [INICIO | {"talle": 56, "presupuesto": 120000, "camisa": None}],
     {"accion": "aclarar", "minimo": 134000}),
    ("Cambio de color y presupuesto", [INICIO, {"color": "verde"}, {"presupuesto": 230000}],
     {"accion": "recomendar", "total": 227900, "ids": ["SAC-0451", "CAM-1150"]}),
    ("Sin stock de camisa", [INICIO | {"camisa": "XL"}], {"accion": "aclarar", "campo": "camisa"}),
]
db = catalogo()
informe = []
for nombre, entradas, esperado in CASOS:
    estado = {}
    for entrada in entradas:
        estado = actualizar(estado, entrada)
        salida = recomendar(db, estado)
    resultado = dict(salida)
    if salida["accion"] == "recomendar":
        productos = salida["catalogo"]
        resultado["ids"] = [p["id"] for p in productos]
        for p in productos:
            talle = str(estado["talle"]) if p["id"].startswith("SAC") else estado["camisa"]
            fila = db.execute("SELECT precio, unidades FROM producto JOIN stock USING(id) "
                              "WHERE id=? AND talle=?", (p["id"], talle)).fetchone()
            assert fila and tuple(fila) == (p["precio"], p["unidades"]) and p["unidades"] > 0
            assert p["talle"] == talle
        assert sum(p["precio"] for p in productos) == salida["total"] <= estado["presupuesto"]
        assert {"GUIA-07", "GUIA-12", "GUIA-03"} <= {g["id"] for g in salida["guias"]}
    informe.append(dict(caso=nombre, entradas=entradas, esperado=esperado, observado=salida,
                        aprobado=all(resultado.get(k) == v for k, v in esperado.items())))
print(json.dumps(informe, ensure_ascii=False, indent=2))
raise SystemExit(0 if all(c["aprobado"] for c in informe) else 1)
