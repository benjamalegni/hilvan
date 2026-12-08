"""Structured extraction with Ollama. Changes go to the graph for validation."""
import json
import re
from pathlib import Path
from urllib.request import Request, urlopen

from .data import FIELDS, color_words, normalize, requested_categories

MODEL = "qwen2.5:3b"
PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"
# In a compound request, external words appear (a color, a number, a garment...).
NAVIGATION_WORDS = set("""
    a algo alternativa alternativas algun alguna conjunto conjuntos de diferente distinta el elegi elegir en
    favor hay la mas me modelo modelos mostra mostrame muestrame opcion opciones otro otra
    para pasemos por podes podrias proba quiero recibida recomendacion siguiente tenes un una
    saco sacos ver veamos
""".split())

# Explicit absence is a valid answer. An omitted wardrobe field still needs a question.
NO_OWN_CLOTHES = re.compile(
    r"\b(?:sin (?:ropa propia|prendas propias)|"
    r"no (?:llevo|tengo|uso|traigo|voy a usar) (?:ropa propia|prendas propias|"
    r"ninguna prenda(?: propia)?|nada (?:mio|propio)))"
    r"(?=\s*(?:$|[.,;!?]|\by (?:uso|busco|quiero|tengo|puedo)\b))")


def alternative_prompt():
    optimized = PROMPTS_DIR / "selected.json"
    if optimized.exists():
        return json.loads(optimized.read_text())["prompt"]
    return (PROMPTS_DIR / "alternative.txt").read_text().strip()


def chat(model, system, message, schema):
    if callable(model):
        return model(system, message, schema)
    body = {"model": model, "stream": False, "format": schema,
            "options": {"temperature": 0, "seed": 42},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": message}]}
    request = Request("http://127.0.0.1:11434/api/chat", json.dumps(body).encode(),
                      {"Content-Type": "application/json"})
    with urlopen(request, timeout=120) as response:
        return json.loads(json.load(response)["message"]["content"])


def classify_alternative(model, prompt, message):
    value = chat(model, prompt, message, {"type": "boolean"})
    if type(value) is not bool:
        raise ValueError("El clasificador de alternativas debe devolver un booleano.")
    return value


def infer_occasion_style(model, event, options):
    choices = options + ["especializado", "incierto"]
    prompt = ("Clasificá la vestimenta apropiada para el evento indicado. Elegí un estilo sólo si "
              "la descripción da motivos suficientes. Para deporte, equipo técnico, uniforme, esmoquin "
              "obligatorio o protección respondé especializado. Ante ambigüedad respondé incierto.")
    return chat(model, prompt, event, {"type": "string", "enum": choices})


def explicit_purchase(message):
    """Read the object of a purchase request, separately from clothes already owned."""
    scope = None
    # A second request after a negation can still specify what to buy.
    clauses = re.split(r"[.;!?]|\bpero\b|,\s*(?=(?:no|solo|busco|quiero|necesito)\b)"
                       r"|(?=\b(?:tengo|llevo|uso)\b)", normalize(message))
    for clause in clauses:
        intent = re.search(r"\b(?:busco|buscando|quiero|necesito|comprar|comprame|agrega(?:me)?|sumame|solo)\b", clause)
        if not intent or re.search(r"\bno\s*$", clause[:intent.start()]):
            continue
        if intent[0] == "solo" and re.search(r"\b(?:tengo|llevo|uso)\b", clause[:intent.start()]):
            continue
        target = re.split(r"\b(?:para combinar|que combine|con mi|con el que|porque|sin|no)\b", clause[intent.end():])[0]
        jacket = bool(re.search(r"\b(?:sacos?|americanas?|blaz[ée]rs?)\b", target))
        shirt = bool(re.search(r"\bcamisas?\b", target))
        if re.search(r"\b(?:vestidos?|pantalones|pantalon|zapatos?|zapatillas?|faldas?|corbatas?)\b", target):
            scope = "otra"
        elif jacket or shirt:
            scope = "conjunto" if jacket and shirt else ("camisa" if shirt else "saco")
    return scope


def explicit_reply(agreement, previous):
    """Resolve unambiguous single-field answers before asking the LLM for a patch."""
    if (previous.get("campo") == "presupuesto" and type(previous.get("minimo")) is int
            and agreement in {"si", "acepto", "si acepto", "dale", "de acuerdo"}):
        return {"presupuesto": previous["minimo"]}
    # For a single explicit amount, read the pesos as written. Compound requests
    # still go through the model so a change of size, color or occasion is kept.
    budget = re.fullmatch(
        r"(?:(?P<label>(?:(?:subo|bajo|aumento|cambio|ajusto|reduzco)\s+)?"
        r"(?:(?:mi|el)\s+)?(?:presupuesto|limite|tope)(?:\s+(?:ahora|es|de|a|hasta))*|hasta)\s*[:=]?\s*)?"
        r"(?:\$\s*|ars\s*)?(?P<amount>\d{1,3}(?:\.\d{3})+|\d+)(?P<mil>\s+mil)?(?:\s*(?:pesos|ars))?",
        agreement)
    if budget and (budget["label"] or previous.get("campo") == "presupuesto"):
        pesos = int(budget["amount"].replace(".", "")) * (1000 if budget["mil"] else 1)
        return {"presupuesto": pesos}
    if previous.get("campo") == "talle":
        size = re.fullmatch(r"(?:talle\s+)?([1-9]\d*)", agreement)
        if size:
            return {"talle": int(size[1])}
    if previous.get("campo") == "camisa":
        size = re.fullmatch(r"(?:talle\s+)?(xxs|xs|s|m|l|xl|xxl|xxxl)", agreement)
        if size:
            return {"camisa": size[1].upper()}
    if previous.get("campo") == "propias" and agreement in {"ninguna", "nada", "ninguna prenda"}:
        return {"propias": "ninguna"}
    if agreement in {"cualquier color", "me da igual el color", "sin preferencia de color"}:
        return {"color": None, "sin_color": None}
    return None


def update_colors(changes, state, agreement):
    color = r"(?:azul(?:es)?|verdes?|gris(?:es)?|blanc[oa]s?|negr[oa]s?|bordo|beige|roj[oa]s?|marron(?:es)?)\b"
    negative = re.search(
        rf"\b(?:excepto|menos|evitar|evita|que no sea|no quiero)\s+(?:el |en )?"
        rf"({color}(?:(?:,\s*| ni | o | y ){color})*)", agreement)
    earlier = color_words(state.get("sin_color", ""))
    if negative:
        if "cualquier color" in agreement:
            earlier = []
        excluded = list(dict.fromkeys(earlier + color_words(negative[1])))
        changes["sin_color"] = " ".join(excluded)
        preferred = color_words(changes.get("color", state.get("color", "")))
        if set(preferred).intersection(excluded) or "cualquier color" in agreement:
            changes["color"] = None
    elif "cualquier color" in agreement or "me da igual el color" in agreement:
        changes.update(color=None, sin_color=None)
    elif changes.get("color"):
        chosen = color_words(changes["color"])
        if set(chosen).intersection(earlier):
            remaining = [word for word in earlier if word not in chosen]
            changes["sin_color"] = " ".join(remaining) or None


def interpret(model, state, message, previous=None):
    previous = previous or {}
    agreement = normalize(message).strip(" ¡!¿?.,\t\n")
    reply = explicit_reply(agreement, previous)
    if reply is not None:
        return reply | {"alternativa": False}
    alternative = bool(state) and classify_alternative(model, alternative_prompt(), message)
    words = set(re.findall(r"\w+", normalize(message)))
    if alternative and words and words <= NAVIGATION_WORDS:
        return {"alternativa": True}
    properties = {key: {"type": ["integer" if kind is int else "string", "null"]}
                  for key, kind in FIELDS.items() if key not in {"sin_color", "compra"}}
    properties["quitar"] = {"type": "array", "items": {"enum": list(properties)}}
    schema = {"type": "object", "properties": properties, "required": list(properties),
              "additionalProperties": False}
    system = (PROMPTS_DIR / "base.txt").read_text().strip()
    context = {"preferencias_previas": state, "campo_preguntado": previous.get("campo")}
    data = chat(model, system + " Contexto: " + json.dumps(context, ensure_ascii=False), message, schema)
    removed = data.pop("quitar")
    # Only an existing preference can be cancelled; first-turn extraction may echo field names here.
    cancellation = re.search(r"\b(?:sin|solo|quita\w*|elimina\w*|olvida\w*|cancela\w*|"
                             r"cualquier|ya no|no quiero|no necesito|me da igual)\b", agreement)
    removed = [key for key in removed if key in state and cancellation]
    changes = {key: value for key, value in data.items() if value is not None and value != "null"}
    if NO_OWN_CLOTHES.search(agreement):
        changes["propias"] = "ninguna"
    # A color mentioned only inside the user's own garment does not restrict the jacket.
    color = normalize(changes.get("color", ""))
    own = normalize(changes.get("propias", state.get("propias", "")))
    if color and own and color in own:
        rest = normalize(message).replace(own, "")
        if color not in rest:
            changes.pop("color")
    scope = explicit_purchase(message)
    if scope:
        if (scope in {"camisa", "saco"} and state and state.get("compra") != "otra"
                and re.search(r"\b(?:agrega(?:me)?|sumame)\b", agreement)
                and set(requested_categories(state)) | {scope} == {"saco", "camisa"}):
            scope = "conjunto"
        changes["compra"] = scope
    update_colors(changes, state, agreement)
    changes["alternativa"] = alternative
    return dict.fromkeys(removed) | changes
