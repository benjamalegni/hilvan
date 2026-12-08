"""Retrieval of style guides and product cards by concepts and cosine similarity."""
import math
import re

from .data import normalize

# Concepts group terms from the guides and card names.
CONCEPTS = {
    "fresco": {"verano", "lino", "tropical", "algodon", "liviano"},
    "formal": {"boda", "casamiento", "noche", "marino", "carbon", "botella"},
    "oscuro": {"negro", "noche", "marino", "carbon", "botella", "oscuro"},
    "claro": {"blanco", "blanca", "beige", "clara"},
    "abrigo": {"invierno", "lana", "terciopelo"},
}


def vectorize(text):
    words = set(re.findall(r"\w+", normalize(text)))
    return {**dict.fromkeys(words, 1), **{
        "concepto_" + key: 2 for key, terms in CONCEPTS.items() if words & terms}}


def cosine(a, b):
    norm = math.sqrt(sum(x*x for x in a.values()) * sum(x*x for x in b.values()))
    return sum(x * b.get(key, 0) for key, x in a.items()) / norm if norm else 0.0


def has_black_pants(request):
    return bool(re.search(r"\bpantalon(?:es)?\s+negros?\b", normalize(request["propias"])))


def search(db, request):
    event = normalize(request["evento"])
    is_wedding = re.search(r"\b(?:casamiento|boda)\b", event) and "noche" in event.split()
    is_summer = normalize(request["estacion"].strip()) == "verano"
    if not is_wedding or not is_summer:
        field = "evento" if not is_wedding else "estacion"
        return {}, dict(accion="sin evidencia", campo=field,
                        detalle="Las guías cubren casamientos de noche en verano. "
                                "¿Te sirve una consulta para esa ocasión y estación?")

    sources = [("GUIA-07", "casamiento"), ("GUIA-03", "verano")]
    if has_black_pants(request):
        sources.append(("GUIA-12", '"pantalón negro"'))
    guides = []
    for source, query in sources:
        row = db.execute("SELECT id,texto FROM guias WHERE guias MATCH ? AND id=?",
                         (query, source)).fetchone()
        if not row:
            return {}, dict(accion="sin evidencia", campo="guias",
                            detalle="Falta una guía para respaldar esta combinación. "
                                    "¿Qué preferencia de estilo podríamos revisar?")
        guides.append(dict(row))

    query = " ".join(request.get(key, "") for key in ("evento", "estacion", "propias", "color"))
    cards = []
    for category in (["saco", "camisa"] if "camisa" in request else ["saco"]):
        vector = vectorize(query + " " + category)
        rows = db.execute("SELECT id,texto FROM fichas WHERE fichas MATCH ?", (category,))
        items = [dict(id=row["id"], texto=row["texto"], categoria=category,
                      similitud=round(cosine(vector, vectorize(row["texto"])), 6)) for row in rows]
        if not items:
            return dict(guias=guides, fichas=cards), dict(
                accion="sin evidencia", campo="fichas",
                detalle=f"Faltan fichas de {category} para documentar el conjunto. "
                        "¿Podrías aportar esa prenda o cambiar el pedido?")
        cards.extend(sorted(items, key=lambda item: (-item["similitud"], item["id"])))
    return dict(guias=guides, fichas=cards), None
