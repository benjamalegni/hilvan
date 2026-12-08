"""Three binary metrics. The oracle reads source data independently of the graph."""
import json

from core.data import CATALOG_PATH, SOURCES_PATH, color_words, normalize

DATA = json.loads(CATALOG_PATH.read_text())
GUIDES = {g["id"]: g for g in json.loads(SOURCES_PATH.read_text())}
PRODUCTS = {product["id"]: product for product in DATA["sacos"] + DATA["camisas"]}


def expected_kinds(request):
    scope = request.get("compra")
    if scope == "camisa":
        return ["CAM"]
    if scope == "conjunto" or (scope is None and "camisa" in request):
        return ["SAC", "CAM"]
    return ["SAC"]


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
    own = normalize(request.get("propias", ""))
    if "pantalon negro" in own or "pantalones negros" in own:
        guides.add("GUIA-12")
    cards = {product["id"] for product in evidence.get("fichas", [])}
    kinds = expected_kinds(request)
    expected_cards = {sku for sku in PRODUCTS if sku[:3] in kinds}
    # Independent editorial judgment for a summer night wedding (guides 07 and 03).
    references = {"SAC-0417", "SAC-0388", "SAC-0233", "SAC-0451"}
    first = [card["id"] for card in evidence.get("fichas", []) if card["id"].startswith("SAC")][:3]
    if kinds == ["CAM"]:
        first = [card["id"] for card in evidence.get("fichas", [])][:2]
    return (len(set(expected.get("pertinentes", references)).intersection(first)) >= (1 if "pertinentes" in expected else 2)
            and guides == {guide["id"] for guide in evidence.get("guias", [])} and cards == expected_cards
            and all(PRODUCTS[card["id"]]["n"] == card["texto"] for card in evidence["fichas"]))


def inventory_matches_sources(evidence, request):
    """Reconstruct each checked row from the source JSON, including absent sizes."""
    expected_rows = []
    for card in evidence.get("fichas", []):
        sku = card.get("id")
        original = PRODUCTS.get(sku)
        if not original:
            return False
        field = "talle" if sku.startswith("SAC-") else "camisa"
        if field not in request:
            return False
        size = str(request[field]).strip().upper()
        expected_rows.append(dict(id=sku, talle=size, precio=original["price"],
                                  unidades=original["stock"].get(size)))
    return bool(expected_rows) and expected_rows == evidence.get("inventario")


def check_fidelity(result, expected, request):
    evidence = result.get("evidencia", {})
    if any(GUIDES.get(guide["id"], {}).get("texto") != guide["texto"] for guide in evidence.get("guias", [])):
        return False
    sources = {g["campo"]: GUIDES[g["id"]] for g in evidence.get("guias", [])}
    if result.get("accion") in {"aclarar", "recomendar"} and not inventory_matches_sources(evidence, request):
        return False
    if result["accion"] != "recomendar":
        if "catalogo" in result or "total" in result:
            return False
        # For commercial clarifications the oracle also checks the material claim.
        if "minimo" in expected:
            return result.get("minimo") == expected["minimo"] and str(expected["minimo"]) in result.get("detalle", "")
        if expected.get("campo") == "stock":
            if not {"evento", "estacion"} <= sources.keys():
                return False
            jackets = [product for product in DATA["sacos"] if product["col"] == request["color"] and
                       min(sources[k]["afinidades"][product["id"]] for k in ("evento", "estacion")) >= .5]
            return bool(jackets) and all(product["stock"].get(str(request["talle"]), 0) == 0 for product in jackets)
        if expected.get("campo") == "camisa" and "camisa" in request:
            return all(product["stock"].get(request["camisa"], 0) == 0 for product in DATA["camisas"])
        return result["accion"] == expected["accion"] and result.get("campo") == expected.get("campo")
    documents = {card["id"] for card in evidence.get("fichas", [])}
    products = result.get("catalogo", [])
    if (not products or not {"evento", "estacion"} <= sources.keys()
            or result.get("propias") != request.get("propias") or result.get("guias") != evidence.get("guias")
            or [product["id"][:3] for product in products] != expected_kinds(request)):
        return False
    for item in products:
        if item.get("id") not in documents or item.get("id") not in PRODUCTS:
            return False
        original = PRODUCTS[item["id"]]
        jacket = item["id"].startswith("SAC")
        size = str(request["talle"] if jacket else request["camisa"]).strip().upper()
        if not (item["nombre"] == original["n"] and item["talle"] == size and item["precio"] == original["price"]
                and item["unidades"] == original["stock"].get(size, 0) and item["unidades"] > 0):
            return False
        if jacket or len(products) == 1:
            family = normalize(original["col"])
            if family in color_words(request.get("sin_color", "")):
                return False
            if "color" in request and family not in color_words(request["color"]):
                return False
    source = result.get("fuente_explicacion")
    if source not in {g["id"] for g in result["guias"]} or GUIDES[source]["texto"] not in result["criterio"]:
        return False
    best = result["ranking"]["compatibilidad"][0]
    sku = products[0]["id"]
    contributions = {}
    if sku.startswith("SAC"):
        contributions = {"ocasion": sources["evento"]["afinidades"][sku],
                     "temporada": sources["estacion"]["afinidades"][sku]}
    if sku.startswith("SAC") and "propias" in sources:
        contributions["combina"] = sources["propias"]["afinidades"][sku]
    if products[-1]["id"].startswith("CAM"):
        contributions["camisa_lino"] = sources["estacion"].get("bono_camisa_lino", 0) if "lino" in products[-1]["nombre"] else 0
    if any(request[key] not in result["criterio"] for key in ("evento", "estacion")):
        return False
    return (best["ids"] == [product["id"] for product in products] and best["aportes"] == contributions
            and best["puntaje"] == round(sum(contributions.values()), 4)
            and sum(product["precio"] for product in products) == result["total"] <= request["presupuesto"])


METRICS = {"pertinencia": check_relevance, "fidelidad": check_fidelity, "accion": check_action}
