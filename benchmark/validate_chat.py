"""Real conversational benchmark. Requires Ollama running with the model installed."""
import argparse
import json
import re
from contextlib import closing
from pathlib import Path
from core.assistant import run_turn
from core.data import INITIAL_REQUEST, normalize, open_catalog
from benchmark.cases import TYPICAL, GREEN, TIGHT_BUDGET as GREEN_BUDGET
from benchmark.rubric import METRICS
from core.interpreter import MODEL

WEDDING = "Tengo un casamiento de noche en verano. Tengo un pantalón negro, uso saco 50 y camisa M. Puedo gastar hasta 280000 pesos."
TIGHT_BUDGET = "Voy a una boda de noche en verano con mi pantalón negro. Busco solo saco en talle 56 por hasta 120000 pesos."
W = INITIAL_REQUEST
GREEN_REQUEST = W | dict(color="verde oscuro", presupuesto=230000)
JACKET = dict(evento="boda de noche", estacion="verano", propias="pantalón negro", talle=56,
              compra="saco", presupuesto=120000)
SHIRT = dict(evento="boda de noche", estacion="verano", propias="saco azul y pantalón negro",
             compra="camisa", camisa="M", presupuesto=60000)
CASES = [
    [(WEDDING, W, TYPICAL),
     ("Mostrame otra opción", W, GREEN),
     ("Prefiero verde oscuro y ahora tengo hasta 230000 pesos", GREEN_REQUEST, GREEN_BUDGET),
     ("¿Tenés otra alternativa?", GREEN_REQUEST,
      dict(accion="aclarar", campo="presupuesto", minimo=243900, menciona=["alternativa", "243900"])),
     ("Sí", GREEN_REQUEST | dict(presupuesto=243900), GREEN),
     ("Mostrame otra opción", GREEN_REQUEST | dict(presupuesto=243900),
      dict(accion="aclarar", campo="alternativa", menciona=["viste"]))],
    [(TIGHT_BUDGET, JACKET, dict(accion="aclarar", campo="presupuesto", minimo=134000, menciona=["134000"])),
     ("Subo mi presupuesto a 134000 pesos", JACKET | dict(presupuesto=134000),
      dict(accion="recomendar", ids=["SAC-0233"], total=134000))],
    [(WEDDING.replace("camisa M", "camisa XL"), W | dict(camisa="XL"),
      dict(accion="aclarar", campo="camisa", menciona=["XL"]))],
    [(WEDDING.replace("un casamiento de noche", "una excursión a la montaña"),
      W | dict(evento="excursión a la montaña"), dict(accion="sin evidencia", campo="estilo", menciona=["estilo"]))],
    [("Tengo una cena de trabajo en invierno. Llevo mi pantalón negro. Uso saco 52 y camisa M. Tengo 350000 pesos.",
      W | dict(evento="cena de trabajo", estacion="invierno", talle=52, presupuesto=350000),
      dict(accion="recomendar", total=150900, ids=["SAC-0187", "CAM-1150"],
           guias=["GUIA-10", "GUIA-04"], pertinentes=["SAC-0187"]))],
    [("Voy a la inauguración de una biblioteca en verano. El código es elegante sport. "
      "Tengo un pantalón negro, uso saco 50 y camisa M y puedo gastar 280000 pesos.",
      W | dict(evento="inauguración de biblioteca", estilo="elegante sport"),
      GREEN | dict(guias=["EST-03", "GUIA-03"], pertinentes=["SAC-0451", "SAC-0388"]))],
    [(WEDDING.replace("saco 50 y ", ""), {k:v for k,v in W.items() if k!="talle"},
      dict(accion="preguntar", campo="talle", menciona=["talle"])), ("Talle 50", W, TYPICAL)],
    [("Tengo un casamiento de noche en verano, llevo pantalón negro y uso saco 50. "
      "Quiero comprar un saco y una camisa. Tengo 280000 pesos.",
      {k:v for k,v in W.items() if k!="camisa"} | dict(compra="conjunto"),
      dict(accion="preguntar", campo="camisa", menciona=["camisa","talle"])),
     ("M", W | dict(compra="conjunto"), TYPICAL)],
    [("Para mi boda de noche en verano ya tengo un saco azul y un pantalón negro. "
      "Busco solo una camisa M, tengo 60000 pesos.", SHIRT,
      dict(accion="recomendar", ids=["CAM-1102"], total=54900, pertinentes=["CAM-1102","CAM-1150"]))],
    [("Voy a una boda de noche en verano, llevo pantalón negro. Busco solo saco talle 50, "
      "cualquier color menos azul, hasta 280000 pesos.",
      JACKET | dict(talle=50, presupuesto=280000, sin_color="azul"),
      dict(accion="recomendar", ids=["SAC-0451"], total=189000)),
     ("Ahora quiero azul", JACKET | dict(talle=50, presupuesto=280000, color="azul"),
      dict(accion="recomendar", ids=["SAC-0388"], total=198500)),
     ("Me da igual el color", JACKET | dict(talle=50, presupuesto=280000),
      dict(accion="recomendar", ids=["SAC-0388"], total=198500))],
    [("Tengo una cena de trabajo en invierno. No llevo ropa propia. Uso saco 52 y camisa M. Tengo $350.000.",
      W | dict(evento="cena de trabajo", estacion="invierno", propias="ninguna", talle=52, presupuesto=350000),
      dict(accion="recomendar", total=150900, ids=["SAC-0187", "CAM-1150"],
           guias=["GUIA-10", "GUIA-04"], pertinentes=["SAC-0187"]))],
]


def equivalent_text(value):
    # Articles and punctuation in a paraphrase do not change an owned item or occasion.
    return [word for word in re.findall(r"\w+", normalize(str(value)))
            if word not in {"el", "la", "un", "una", "mi", "y"}]


def matches_request(state, oracle):
    if state.keys() != oracle.keys():
        return False
    for field, expected in oracle.items():
        if field in {"evento", "propias"}:
            if equivalent_text(state[field]) != equivalent_text(expected):
                return False
        elif state[field] != expected:
            return False
    return True


def validate(backend="Ollama", model=MODEL):
    records = []
    with closing(open_catalog()) as db:
        for case, turns in enumerate(CASES, 1):
            state, seen, previous = {}, [], {}
            for text, oracle, expected in turns:
                turn = run_turn(db, state, seen, message=text, previous=previous, model=model)
                state, seen, output = turn["pedido"], turn["vistos"], turn["salida"]
                context_ok = matches_request(state, oracle)
                # Permit equivalent surface forms only after checking their meaning against the fixture.
                request = oracle | {k: state[k] for k in ("evento","propias") if k in state and
                                    equivalent_text(state[k]) == equivalent_text(oracle.get(k))}
                metrics = {name: check(output, expected, request) for name, check in METRICS.items()}
                records.append(dict(caso=case, mensaje=text, esperado=expected, pedido_esperado=oracle,
                                    cambios=turn["cambios"], pedido_observado=state, observado=output,
                                    contexto=context_ok, metricas=metrics, aprobado=context_ok and all(metrics.values())))
                previous = output
    return dict(modelo=MODEL, backend=backend, turnos=records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gguf", help="In-process alternative with llama-cpp-python")
    parser.add_argument("--salida", type=Path, help="Guardar el informe completo en JSON")
    args = parser.parse_args()
    if args.gguf:
        from core.local_model import load_gguf
        report = validate("llama.cpp CPU en proceso", load_gguf(args.gguf))
    else:
        report = validate()
    content = json.dumps(report, indent=2, ensure_ascii=False)
    if args.salida:
        args.salida.parent.mkdir(parents=True, exist_ok=True)
        args.salida.write_text(content + "\n")
        passed = sum(turn["aprobado"] for turn in report["turnos"])
        print(f"{passed}/{len(report['turnos'])} turnos aprobados en {len(CASES)} conversaciones. "
              f"Informe en {args.salida}")
    else:
        print(content)
    raise SystemExit(0 if all(record["aprobado"] for record in report["turnos"]) else 1)
