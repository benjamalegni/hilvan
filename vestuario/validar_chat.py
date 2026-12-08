"""Benchmark conversacional real. Requiere Ollama activo con el modelo instalado."""
import json
from asistente import MODELO, catalogo, interpretar, resolver_turno

BODA = "Tengo un casamiento de noche en verano. Tengo un pantalón negro, uso saco 50 y camisa M. Puedo gastar hasta 280000 pesos."
AJUSTADO = "Voy a una boda de noche en verano con mi pantalón negro. Busco solo saco en talle 56 por hasta 120000 pesos."
CASOS = [
    [(BODA, {"accion": "recomendar", "total": 253400}),
     ("Mostrame otra opción", {"accion": "recomendar", "saco_distinto": True}),
     ("Prefiero verde oscuro y ahora tengo hasta 230000 pesos", {"accion": "recomendar", "total": 227900}),
     ("¿Tenés otra alternativa?", {"accion": "aclarar", "campo": "alternativa"})],
    [(AJUSTADO, {"accion": "aclarar", "minimo": 134000}),
     ("Subo mi presupuesto a 134000 pesos", {"accion": "recomendar", "total": 134000})],
    [(BODA.replace("camisa M", "camisa XL"), {"accion": "aclarar", "campo": "camisa"})],
    [(BODA.replace("un casamiento de noche", "una excursión a la montaña"), {"accion": "sin evidencia"})],
    [(BODA.replace("saco 50 y ", ""), {"accion": "preguntar", "campo": "talle"}),
     ("Talle 50", {"accion": "recomendar", "total": 253400})],
]
db = catalogo()
registro = []
for caso, turnos in enumerate(CASOS, 1):
    estado, vistos, salida = {}, [], None
    for texto, esperado in turnos:
        anterior = salida
        cambios = interpretar(MODELO, estado, texto, anterior)
        estado, vistos, salida = resolver_turno(db, estado, vistos, cambios)
        observado = dict(salida)
        if "saco_distinto" in esperado:
            observado["saco_distinto"] = bool(salida.get("catalogo") and anterior.get("catalogo")
                and salida["catalogo"][0]["id"] != anterior["catalogo"][0]["id"])
        registro.append(dict(caso=caso, mensaje=texto, esperado=esperado, cambios=cambios,
                             observado=observado, aprobado=all(observado.get(k) == v for k, v in esperado.items())))
print(json.dumps(dict(modelo=MODELO, turnos=registro), indent=2, ensure_ascii=False))
raise SystemExit(0 if all(r["aprobado"] for r in registro) else 1)
