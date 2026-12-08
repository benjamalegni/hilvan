"""Hilván fitting assistant. One turn per graph invocation."""
import argparse
from functools import partial
import json
import sys
from typing import TypedDict
from urllib.error import URLError

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph

from .data import INITIAL_REQUEST, normalize, open_catalog, requested_categories, update_request
from .interpreter import MODEL, chat, infer_occasion_style, interpret
from .memory import session
from .ranking import rank_options, read_inventory, verify_availability
from .retrieval import search

QUESTIONS = {
    "evento": "¿A qué evento vas y en qué momento del día?",
    "estacion": "¿En qué estación es el evento?",
    "propias": "¿Qué prendas tuyas querés usar? Podés indicar «ninguna».",
    "camisa": "¿Qué talle de camisa usás?",
    "talle": "¿Qué talle de saco usás?",
    "presupuesto": "¿Cuánto querés gastar como máximo en pesos?",
}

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
    if (turn.get("anterior", {}).get("alternativa_pendiente") and fields.keys() == {"presupuesto"}
            and ("mensaje" in turn or "alternativa" not in changes)):
        alternative = True
    request = update_request(turn["pedido"], fields)
    seen = turn["vistos"] if alternative or request == turn["pedido"] else []
    categories = requested_categories(request)
    required = ["evento", "estacion", "propias"]
    if "saco" in categories:
        required.append("talle")
    if "camisa" in categories:
        required.append("camisa")
    required.append("presupuesto")
    missing = next((key for key in required if key not in request), None)
    output = dict(accion="preguntar", campo=missing, detalle=QUESTIONS[missing]) if missing else {}
    if request.get("compra") == "otra":
        output = dict(accion="sin evidencia", campo="compra",
                      detalle="El catálogo ofrece sacos y camisas. ¿Te sirve buscar alguna de esas prendas?")
    return dict(pedido=request, vistos=seen, alternativa=alternative, cambios=changes, salida=output)

def retrieve(turn: Turn, config: RunnableConfig):
    settings = config["configurable"]
    infer_style = partial(infer_occasion_style, settings["model"]) if "mensaje" in turn else None
    evidence, problem = search(settings["db"], turn["pedido"], infer_style)
    return dict(evidencia=evidence, salida=problem or {})


def check_availability(turn: Turn, config: RunnableConfig):
    exclude = turn["vistos"] if turn["alternativa"] else []
    candidates, checked = read_inventory(config["configurable"]["db"], turn["pedido"], turn["evidencia"])
    options, problem = verify_availability(candidates, turn["pedido"], exclude)
    return dict(opciones=options, evidencia=turn["evidencia"] | {"inventario": checked}, salida=problem or {})


def score(turn: Turn):
    return {"ranking": rank_options(turn["opciones"], turn["pedido"])}


def present(turn: Turn, config: RunnableConfig):
    evidence = turn.get("evidencia", {})
    if turn["salida"]:
        return {"salida": turn["salida"] | {"evidencia": evidence}}
    request, ranking = turn["pedido"], turn["ranking"]
    best = ranking["compatibilidad"][0]
    items = next(option for option in turn["opciones"] if [item["id"] for item in option] == best["ids"])
    fields = ("id", "nombre", "precio", "talle", "unidades")
    products = [{key: item[key] for key in fields} for item in items]
    occasion = next(g for g in evidence["guias"] if g["campo"] == "evento")
    season = next(g for g in evidence["guias"] if g["campo"] == "estacion")
    criterion = (f"Para tu {request['evento']} en {request['estacion']}, "
                 f"consulté {occasion['id']} ({occasion['nombre']}) y {season['id']} ({season['nombre']}).")
    if "ocasion" in best["aportes"]:
        criterion += (f" El saco suma {best['aportes']['ocasion']:.2f} por ocasión "
                      f"y {best['aportes']['temporada']:.2f} por estación.")
    else:
        criterion += f" La camisa disponible es {products[0]['nombre'].lower()}."
    if occasion.get("tipo") == "estilo general":
        criterion += f" Usé la guía general de estilo {occasion['nombre']} ({occasion['id']})."
    if "combina" in best["aportes"]:
        own = next(g["nombre"] for g in evidence["guias"] if g["campo"] == "propias")
        criterion += f" Combinar con {own} aporta {best['aportes']['combina']:.2f}."
    elif (not any(g["campo"] == "propias" for g in evidence["guias"])
          and normalize(request["propias"]).strip() not in {"ninguna", "ninguno", "nada"}):
        criterion += f" El catálogo carece de una guía específica para combinar con {request['propias']}."
    if best["aportes"].get("camisa_lino"):
        criterion += f" La camisa de lino suma {best['aportes']['camisa_lino']:.2f}."
    if request.get("color"):
        criterion += f" La compra cumple tu preferencia de color ({request['color']})."
    first = evidence["inventario"][0]
    if first["unidades"] == 0:
        criterion += f" La primera ficha recuperada, {first['id']}, tiene 0 unidades en talle {first['talle']}."
    guides = evidence["guias"]
    source = occasion
    if "mensaje" in turn:
        # Extractive RAG: Qwen sees the actual cards and guide texts. It can select
        # only a retrieved guide; Python renders its original text and the SQL facts.
        context = {"pedido": request, "productos_verificados": products, "guias": guides}
        schema = {"type": "object", "properties": {"fuente": {"enum": [g["id"] for g in guides]}},
                  "required": ["fuente"], "additionalProperties": False}
        choice = chat(config["configurable"]["model"],
                      "Elegí la guía recuperada que mejor explique la compra para este pedido. "
                      "Basate en la prenda, la ocasión y el material que figuran en la evidencia.",
                      json.dumps(context, ensure_ascii=False), schema)
        source = next((g for g in guides if g["id"] == choice.get("fuente")), occasion)
    criterion += f" {source['id']}: «{source['texto']}»"
    output = dict(accion="recomendar", propias=request["propias"], catalogo=products,
                  total=sum(item["precio"] for item in products), criterio=criterion, fuente_explicacion=source["id"], ranking=ranking,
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
    entry = dict(pedido=request, vistos=list(seen), anterior=previous or {})
    if message is None:
        entry["cambios"] = changes
    else:
        entry["mensaje"] = message
    return GRAPH.invoke(entry, config={"configurable": {"db": db, "model": model}})


def resolve_turn(db, state, seen, changes, previous=None):
    turn = run_turn(db, state, seen, changes=changes, previous=previous)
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
    mode.add_argument("--demo-chat", action="store_true", help="Run a prepared conversation with local Ollama")
    parser.add_argument("--sesion", help="Key to save and resume the conversation on disk")
    parser.add_argument("--directorio", default=".hilvan", help="NoSQL memory directory")
    args = parser.parse_args()
    model = MODEL if args.demo_chat else args.modelo
    if args.gguf:
        from .local_model import load_gguf
        model = load_gguf(args.gguf)
    db = open_catalog()
    local_context = {}
    turns = ([json.dumps(payload) for payload in (INITIAL_REQUEST, {"alternativa": True}, {"color": "verde"},
                                                  {"presupuesto": 230000}, {"presupuesto": 120000})]
             if args.demo else sys.stdin)

    if args.demo_chat:
        turns = ["Tengo un casamiento de noche en verano. Tengo un pantalón negro, uso saco 50 y camisa M. "
                 "Puedo gastar hasta 280000 pesos.", "Mostrame otra opción", "Mi presupuesto ahora es de 100000 pesos."]

    def process(text, context):
        payload = {"message": text.strip(), "model": model} if model else {"changes": json.loads(text)}
        turn = run_turn(db, context.get("pedido", {}), context.get("vistos", []),
                        previous=context.get("anterior"), **payload)
        pending = {key: turn["salida"][key] for key in ("campo", "minimo", "alternativa_pendiente")
                   if key in turn["salida"]}
        context.update(pedido=turn["pedido"], vistos=turn["vistos"], anterior=pending)
        return turn["salida"]

    had_error = False
    try:
        for turn in turns:
            if not turn.strip():
                continue
            try:
                if args.sesion:
                    with session(args.sesion, args.directorio) as context:
                        output = process(turn, context)
                else:
                    output = process(turn, local_context)
                if args.demo_chat:
                    print(f"Usuario: {turn}")
                    if output["accion"] == "recomendar":
                        for item in output["catalogo"]:
                            print(f"{item['id']} · {item['nombre']} · talle {item['talle']} · ${item['precio']}")
                        print(f"Prendas propias: {output['propias']}. Total: ${output['total']}. {output['criterio']}")
                    else:
                        print(output["detalle"])
                else:
                    print(json.dumps(output, ensure_ascii=False, indent=2))
            except (ValueError, KeyError, URLError, TimeoutError) as error:
                had_error = True
                print(f"No se procesó el turno: {error}", file=sys.stderr)
                if args.demo or args.demo_chat:
                    raise SystemExit(1)
    finally:
        db.close()
    if had_error and not sys.stdin.isatty():
        raise SystemExit(1)


if __name__ == "__main__":
    main()
