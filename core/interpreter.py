"""Structured extraction with Ollama. Changes go to the graph for validation."""
import json
import re
from pathlib import Path
from urllib.request import Request, urlopen

from .data import FIELDS, normalize

MODEL = "qwen2.5:3b"
PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"
# In a compound request, external words appear (a color, a number, a garment...).
NAVIGATION_WORDS = set("""
    a algo alternativa alternativas algun alguna conjunto conjuntos de diferente distinta el elegi elegir en
    favor hay la mas me modelo modelos mostra mostrame muestrame opcion opciones otro otra
    para pasemos por podes podrias proba quiero recibida recomendacion siguiente tenes un una
    saco sacos ver veamos
""".split())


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


def interpret(model, state, message, previous=None):
    previous = previous or {}
    agreement = normalize(message).strip(" ¡!¿?.,\t\n")
    if (previous.get("campo") == "presupuesto" and type(previous.get("minimo")) is int
            and agreement in {"si", "acepto", "si acepto", "dale", "de acuerdo"}):
        return {"presupuesto": previous["minimo"], "alternativa": False}
    alternative = bool(state) and classify_alternative(model, alternative_prompt(), message)
    words = set(re.findall(r"\w+", normalize(message)))
    if alternative and words and words <= NAVIGATION_WORDS:
        return {"alternativa": True}
    properties = {key: {"type": ["integer" if kind is int else "string", "null"]}
                  for key, kind in FIELDS.items()}
    properties["quitar"] = {"type": "array", "items": {"enum": list(FIELDS)}}
    schema = {"type": "object", "properties": properties, "required": list(properties),
              "additionalProperties": False}
    system = (PROMPTS_DIR / "base.txt").read_text().strip()
    context = {"preferencias_previas": state, "campo_preguntado": previous.get("campo")}
    data = chat(model, system + " Contexto: " + json.dumps(context, ensure_ascii=False), message, schema)
    removed = data.pop("quitar")
    # Only an existing preference can be cancelled; first-turn extraction may echo field names here.
    removed = [key for key in removed if key in state]
    changes = {key: value for key, value in data.items() if value is not None}
    # A color mentioned only inside the user's own garment does not restrict the jacket.
    color = normalize(changes.get("color", ""))
    own = normalize(changes.get("propias", state.get("propias", "")))
    if color and own and color in own:
        rest = normalize(message).replace(own, "")
        if color not in rest:
            changes.pop("color")
    changes["alternativa"] = alternative
    return changes | dict.fromkeys(removed)
