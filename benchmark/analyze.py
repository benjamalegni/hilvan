"""Counterfactual comparison by size while keeping the other conditions fixed."""
import json
from contextlib import closing

from core.assistant import resolve_turn
from core.data import INITIAL_REQUEST, open_catalog


def analyze():
    records = []
    with closing(open_catalog()) as db:
        requests = [INITIAL_REQUEST | {"talle": size} for size in (46, 48, 50, 52, 54, 56)]
        for event, season, size in [("cumpleaños", "primavera", 50), ("boda de día", "verano", 50),
                                    ("cena de trabajo", "invierno", 52), ("graduación", "otoño", 50)]:
            requests.append(INITIAL_REQUEST | dict(evento=event, estacion=season, talle=size,
                                                   propias="ninguna", presupuesto=350000))
        for request in requests:
            _, _, output = resolve_turn(db, {}, [], request)
            ranking = output.get("ranking", {})
            semantic = ranking.get("semantico", [])
            compatible = ranking.get("compatibilidad", [])
            records.append(dict(pedido=request, accion=output["accion"], viables=len(semantic),
                                primero_semantico=semantic[0] if semantic else None,
                                primero_compatibilidad=compatible[0]["ids"] if compatible else None,
                                posicion_previa=semantic.index(compatible[0]["ids"]) + 1 if compatible else None,
                                aportes=compatible[0]["aportes"] if compatible else None))
    return records


if __name__ == "__main__":
    print(json.dumps(analyze(), ensure_ascii=False, indent=2))
