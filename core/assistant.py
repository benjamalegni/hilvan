"""Hilván fitting assistant. One turn per graph invocation."""
import argparse
from functools import partial
import json
import sys
from typing import TypedDict
from urllib.error import URLError

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph

from .data import INITIAL_REQUEST, open_catalog, update_request
from .interpreter import MODEL, infer_occasion_style, interpret
from .memory import session
from .ranking import rank_options, verify_availability
from .retrieval import search

QUESTIONS = {
    "evento": "¿A qué evento vas y en qué momento del día?",
    "estacion": "¿En qué estación es el evento?",
    "propias": "¿Qué prendas tuyas querés usar? Podés indicar «ninguna».",
    "talle": "¿Qué talle de saco usás?",
    "presupuesto": "¿Cuánto querés gastar como máximo en pesos?",
}

# esto es un turno de langgraph
class Turn(TypedDict, total=False):
    pedido: dict
    vistos: list
    cambios: dict
    mensaje: str
    anterior: dict
    alternativa: bool
    evidencia: dict
    opciones: list
    ranking: dict
    salida: dict

# punto nro 1:  Identificar preferencias y restricciones
def identify(turn: Turn, config: RunnableConfig):
    if "mensaje" in turn:
        changes = interpret(config["configurable"]["model"], turn["pedido"], turn["mensaje"], turn.get("anterior"))
    else:
        changes = turn["cambios"]
    if not isinstance(changes, dict):
        raise ValueError("Se esperaba un objeto de cambios.")
    fields = changes.copy()
    alternative = fields.pop("alternativa", False)
    if type(alternative) is not bool:
        raise ValueError("La intención de alternativa debe ser booleana.")
    request = update_request(turn["pedido"], fields)
    seen = turn["vistos"] if alternative or request == turn["pedido"] else []
    missing = next((key for key in QUESTIONS if key not in request), None)
    output = dict(accion="preguntar", campo=missing, detalle=QUESTIONS[missing]) if missing else {}
    return dict(pedido=request, vistos=seen, alternativa=alternative, cambios=changes, salida=output)

# punto nro 2: Recuperar candidatos con RAG
def retrieve(turn: Turn, config: RunnableConfig):
    settings = config["configurable"]
    infer_style = partial(infer_occasion_style, settings["model"]) if "mensaje" in turn else None
    evidence, problem = search(settings["db"], turn["pedido"], infer_style)
    return dict(evidencia=evidence, salida=problem or {})


def check_availability(turn: Turn, config: RunnableConfig):
    exclude = turn["vistos"] if turn["alternativa"] else []
    options, problem = verify_availability(config["configurable"]["db"], turn["pedido"], turn["evidencia"], exclude)
    return dict(opciones=options, salida=problem or {})


def score(turn: Turn):
    return {"ranking": rank_options(turn["opciones"], turn["pedido"])}


def present(turn: Turn):
    evidence = turn.get("evidencia", {})
    if turn["salida"]:
        return {"salida": turn["salida"] | {"evidencia": evidence}}
    request, ranking = turn["pedido"], turn["ranking"]
    best = ranking["compatibilidad"][0]
    items = next(option for option in turn["opciones"] if [item["id"] for item in option] == best["ids"])
    fields = ("id", "nombre", "precio", "talle", "unidades")
    products = [{key: item[key] for key in fields} for item in items]
    criterion = f"Para tu {request['evento']} en {request['estacion']}, el saco suma {best['aportes']['ocasion']:.2f} por ocasión y {best['aportes']['temporada']:.2f} por estación."
    occasion = next(g for g in evidence["guias"] if g["campo"] == "evento")
    if occasion.get("tipo") == "estilo general":
        criterion += f" Usé la guía general de estilo {occasion['nombre']} ({occasion['id']})."
    if "combina" in best["aportes"]:
        own = next(g["nombre"] for g in evidence["guias"] if g["campo"] == "propias")
        criterion += f" Combinar con {own} aporta {best['aportes']['combina']:.2f}."
    if best["aportes"].get("camisa_lino"):
        criterion += f" La camisa de lino suma {best['aportes']['camisa_lino']:.2f}."
    if request.get("color"):
        criterion += f" El saco cumple tu preferencia de color ({request['color']})."
    output = dict(accion="recomendar", propias=request["propias"], catalogo=products,
                  total=sum(item["precio"] for item in products), criterio=criterion, ranking=ranking,
                  guias=evidence["guias"], evidencia=evidence)
    seen = list(turn["vistos"])
    if best["ids"] not in seen:
        seen.append(best["ids"])
    return {"salida": output, "vistos": seen}


def build_graph():
    graph = StateGraph(Turn)
    for node in (identify, retrieve, check_availability, score, present):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "identify")
    for source, next_node in (("identify", "retrieve"), ("retrieve", "check_availability"),
                              ("check_availability", "score")):
        graph.add_conditional_edges(source, lambda turn: bool(turn["salida"]),
                                    {True: "present", False: next_node})
    graph.add_edge("score", "present")
    graph.add_edge("present", END)
    return graph.compile()


GRAPH = build_graph()


def run_turn(db, request, seen, *, changes=None, message=None, previous=None, model=MODEL):
    entry = dict(pedido=request, vistos=list(seen))
    if message is None:
        entry["cambios"] = changes
    else:
        entry.update(mensaje=message, anterior=previous or {})
    return GRAPH.invoke(entry, config={"configurable": {"db": db, "model": model}})


def resolve_turn(db, state, seen, changes):
    turn = run_turn(db, state, seen, changes=changes)
    return turn["pedido"], turn["vistos"], turn["salida"]


def recommend(db, state, seen=()):
    return resolve_turn(db, state, seen, {"alternativa": bool(seen)})[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--modelo", help="Chat with Ollama, one message per line")
    mode.add_argument("--gguf", help="In-process chat with a Qwen2.5 3B Instruct GGUF file")
    mode.add_argument("--campos", action="store_true", help="One JSON object per turn")
    mode.add_argument("--demo", action="store_true")
    parser.add_argument("--sesion", help="Key to save and resume the conversation on disk")
    parser.add_argument("--directorio", default=".hilvan", help="NoSQL memory directory")
    args = parser.parse_args()
    model = args.modelo
    if args.gguf:
        from .local_model import load_gguf
        model = load_gguf(args.gguf)
    db = open_catalog()
    local_context = {}
    turns = ([json.dumps(payload) for payload in (INITIAL_REQUEST, {"alternativa": True}, {"color": "verde"},
                                                  {"presupuesto": 230000}, {"presupuesto": 120000})]
             if args.demo else sys.stdin)

    def process(text, context):
        payload = {"mensaje": text, "model": model} if model else {"changes": json.loads(text)}
        turn = run_turn(db, context.get("pedido", {}), context.get("vistos", []),
                        previous=context.get("anterior"), **payload)
        pending = {key: turn["salida"][key] for key in ("campo", "minimo") if key in turn["salida"]}
        context.update(pedido=turn["pedido"], vistos=turn["vistos"], anterior=pending)
        return turn["salida"]

    try:
        for turn in turns:
            try:
                if args.sesion:
                    with session(args.sesion, args.directorio) as context:
                        output = process(turn, context)
                else:
                    output = process(turn, local_context)
                print(json.dumps(output, ensure_ascii=False, indent=2))
            except (ValueError, KeyError, URLError, TimeoutError) as error:
                print(f"No se procesó el turno: {error}", file=sys.stderr)
    finally:
        db.close()


if __name__ == "__main__":
    main()
