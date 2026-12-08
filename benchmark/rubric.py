"""Three binary metrics. The oracle reads source data independently of the graph."""
import json

from core.data import CATALOG_PATH, SOURCES_PATH, normalize

DATA = json.loads(CATALOG_PATH.read_text())
GUIDES = {g["id"]: g for g in json.loads(SOURCES_PATH.read_text())}
PRODUCTS = {product["id"]: product for product in DATA["sacos"] + DATA["camisas"]}


def check_action(result, expected, request):
    for key in ("accion", "campo", "minimo", "total"):
        if key in expected and result.get(key) != expected[key]:
            return False
    if "ids" in expected and [product["id"] for product in result.get("catalogo", [])] != expected["ids"]:
        return False
    if expected["accion"] != "recomendar":
        question = result.get("detalle", "")
        return ("¿" in question and question.endswith("?")
                and all(word.lower() in question.lower() for word in expected["menciona"]))
    return True


def check_relevance(result, expected, request):
    evidence = result.get("evidencia", {})
    if expected["accion"] in ("preguntar", "sin evidencia"):
        return not evidence.get("guias") and not evidence.get("fichas")
    guides = set(expected.get("guias", ["GUIA-07", "GUIA-03"]))
    if request["propias"] == "pantalón negro":
        guides.add("GUIA-12")
    cards = {product["id"] for product in evidence.get("fichas", [])}
    expected_cards = {product["id"] for product in DATA["sacos"]}
    if "camisa" in request:
        expected_cards.update(product["id"] for product in DATA["camisas"])
    # Independent editorial judgment for a summer night wedding (guides 07 and 03).
    references = {"SAC-0417", "SAC-0388", "SAC-0233", "SAC-0451"}
    first = [card["id"] for card in evidence.get("fichas", []) if card["id"].startswith("SAC")][:3]
    return (len(set(expected.get("pertinentes", references)).intersection(first)) >= (1 if "pertinentes" in expected else 2)
            and guides == {guide["id"] for guide in evidence.get("guias", [])} and cards == expected_cards
            and all(PRODUCTS[card["id"]]["n"] == card["texto"] for card in evidence["fichas"]))


def check_fidelity(result, expected, request):
    evidence = result.get("evidencia", {})
    if any(GUIDES.get(guide["id"], {}).get("texto") != guide["texto"] for guide in evidence.get("guias", [])):
        return False
    sources = {g["campo"]: GUIDES[g["id"]] for g in evidence.get("guias", [])}
    if result["accion"] != "recomendar":
        if "catalogo" in result or "total" in result:
            return False
        # For commercial clarifications the oracle also checks the material claim.
        if "minimo" in expected:
            return result.get("minimo") == expected["minimo"] and str(expected["minimo"]) in result.get("detalle", "")
        if expected.get("campo") == "stock":
            jackets = [product for product in DATA["sacos"] if product["col"] == request["color"] and
                       min(sources[k]["afinidades"][product["id"]] for k in ("evento", "estacion")) >= .5]
            return bool(jackets) and all(product["stock"].get(str(request["talle"]), 0) == 0 for product in jackets)
        if expected.get("campo") == "camisa":
            return all(product["stock"].get(request["camisa"], 0) == 0 for product in DATA["camisas"])
        return result["accion"] == expected["accion"] and result.get("campo") == expected.get("campo")
    documents = {card["id"] for card in evidence.get("fichas", [])}
    products = result["catalogo"]
    if (not products or result["propias"] != request["propias"] or result["guias"] != evidence.get("guias")
            or [product["id"][:3] for product in products] != (["SAC", "CAM"] if "camisa" in request else ["SAC"])):
        return False
    for item in products:
        if item.get("id") not in documents or item.get("id") not in PRODUCTS:
            return False
        original = PRODUCTS[item["id"]]
        jacket = item["id"].startswith("SAC")
        size = str(request["talle"] if jacket else request["camisa"]).upper()
        if not (item["nombre"] == original["n"] and item["talle"] == size and item["precio"] == original["price"]
                and item["unidades"] == original["stock"].get(size, 0) and item["unidades"] > 0):
            return False
        if jacket and "color" in request and original["col"] not in normalize(request["color"]).split():
            return False
    best = result["ranking"]["compatibilidad"][0]
    sku = products[0]["id"]
    contributions = {"ocasion": sources["evento"]["afinidades"][sku],
                     "temporada": sources["estacion"]["afinidades"][sku]}
    if "propias" in sources:
        contributions["combina"] = sources["propias"]["afinidades"][sku]
    if len(products) == 2:
        contributions["camisa_lino"] = sources["estacion"].get("bono_camisa_lino", 0) if "lino" in products[1]["nombre"] else 0
    if any(request[key] not in result["criterio"] for key in ("evento", "estacion")):
        return False
    return (best["ids"] == [product["id"] for product in products] and best["aportes"] == contributions
            and best["puntaje"] == round(sum(contributions.values()), 4)
            and sum(product["precio"] for product in products) == result["total"] <= request["presupuesto"])


METRICS = {"pertinencia": check_relevance, "fidelidad": check_fidelity, "accion": check_action}
