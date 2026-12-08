"""Real conversational benchmark. Requires Ollama running with the model installed."""
import argparse
import json
from contextlib import closing
from core.assistant import run_turn
from core.data import open_catalog
from core.interpreter import MODEL

WEDDING = "Tengo un casamiento de noche en verano. Tengo un pantalón negro, uso saco 50 y camisa M. Puedo gastar hasta 280000 pesos."
TIGHT_BUDGET = "Voy a una boda de noche en verano con mi pantalón negro. Busco solo saco en talle 56 por hasta 120000 pesos."
CASES = [
    [(WEDDING, {"accion": "recomendar", "total": 253400}),
     ("Mostrame otra opción", {"accion": "recomendar", "saco_distinto": True}),
     ("Prefiero verde oscuro y ahora tengo hasta 230000 pesos", {"accion": "recomendar", "total": 227900}),
     ("¿Tenés otra alternativa?", {"accion": "aclarar", "campo": "alternativa"})],
    [(TIGHT_BUDGET, {"accion": "aclarar", "minimo": 134000}),
     ("Subo mi presupuesto a 134000 pesos", {"accion": "recomendar", "total": 134000})],
    [(WEDDING.replace("camisa M", "camisa XL"), {"accion": "aclarar", "campo": "camisa"})],
    [(WEDDING.replace("un casamiento de noche", "una excursión a la montaña"), {"accion": "sin evidencia"})],
    [("Tengo una cena de trabajo en invierno. Llevo mi pantalón negro. Uso saco 52 y camisa M. Tengo 350000 pesos.",
      {"accion": "recomendar", "total": 150900})],
    [("Voy a la inauguración de una biblioteca en verano. El código es elegante sport. "
      "Tengo un pantalón negro, uso saco 50 y camisa M y puedo gastar 280000 pesos.",
      {"accion": "recomendar", "total": 243900})],
    [(WEDDING.replace("saco 50 y ", ""), {"accion": "preguntar", "campo": "talle"}),
     ("Talle 50", {"accion": "recomendar", "total": 253400})],
]


def validate(backend="Ollama", model=MODEL):
    records = []
    with closing(open_catalog()) as db:
        for case, turns in enumerate(CASES, 1):
            state, seen, previous = {}, [], {}
            for text, expected in turns:
                turn = run_turn(db, state, seen, message=text, previous=previous, model=model)
                state, seen, output = turn["pedido"], turn["vistos"], turn["salida"]
                observed = dict(output)
                if "saco_distinto" in expected:
                    observed["saco_distinto"] = bool(output.get("catalogo") and previous.get("catalogo")
                        and output["catalogo"][0]["id"] != previous["catalogo"][0]["id"])
                records.append(dict(caso=case, mensaje=text, esperado=expected, cambios=turn["cambios"],
                                    observado=observed, aprobado=all(observed.get(key) == value for key, value in expected.items())))
                previous = output
    return dict(modelo=MODEL, backend=backend, turnos=records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gguf", help="In-process alternative with llama-cpp-python")
    args = parser.parse_args()
    if args.gguf:
        from core.local_model import load_gguf
        report = validate("llama.cpp CPU en proceso", load_gguf(args.gguf))
    else:
        report = validate()
    print(json.dumps(report, indent=2, ensure_ascii=False))
    raise SystemExit(0 if all(record["aprobado"] for record in report["turnos"]) else 1)
