"""Retrieval of style guides and product cards by concepts and cosine similarity."""
import math
import re

from .data import normalize, requested_categories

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


def guide_rows(db, field):
    return list(db.execute("""SELECT g.id, g.texto, g.campo, g.nombre, g.terminos_busqueda, a.alias
                              FROM guia g JOIN alias_guia a USING(id) WHERE g.campo=?""", (field,)))


def matching_guides(rows, text, phrase_only=False):
    tokens = re.findall(r"\w+", normalize(text))
    words = set(tokens)
    phrase = " " + " ".join(tokens) + " "
    matches = []
    for row in rows:
        alias = row["alias"]
        matched = f" {alias} " in phrase if phrase_only else set(alias.split()) <= words
        if matched:
            matches.append(row)
    if phrase_only:
        # "elegante sport" is a single dress code, even though "elegante" also appears.
        matches = [row for row in matches if not any(
            row["alias"] != other["alias"] and f" {row['alias']} " in f" {other['alias']} "
            for other in matches)]
    return list({row["id"]: row for row in matches}.values())


def occasion_guide(db, request, infer_style):
    event = request["evento"]
    explicit = request.get("estilo")
    styles = guide_rows(db, "estilo")
    options = list(dict.fromkeys(row["nombre"] for row in styles))
    events = guide_rows(db, "evento")
    matches = matching_guides(events, event)
    if not explicit and len(matches) == 1:
        return matches[0], None
    if not explicit and not matches:
        # A shared occasion name (e.g. boda) can require a time of day.
        words = set(re.findall(r"\w+", normalize(event))) - {"para", "un", "una", "el", "la", "mi", "de"}
        matches = [row for row in events if words and words <= set(row["alias"].split())]
    if not explicit and len({row["id"] for row in matches}) > 1:
        labels = ", ".join(dict.fromkeys(row["nombre"] for row in matches))
        return None, dict(accion="sin evidencia", campo="evento", detalle=f"¿Cuál corresponde a tu evento: {labels}?")

    matches = matching_guides(styles, explicit or event, phrase_only=True)
    if len(matches) == 1:
        return matches[0], None
    if not matches and infer_style:
        description = f"{event}. Estilo solicitado: {explicit}" if explicit else event
        style = infer_style(description, options)
        selected = next((row for row in styles if row["nombre"] == style), None)
        if selected:
            return selected, None
        if style == "especializado":
            return None, dict(accion="sin evidencia", campo="estilo",
                              detalle=f"Para {event}, el catálogo de sacos y camisas no respalda la vestimenta especializada. "
                                      f"Si buscás un conjunto social para otra parte de esa actividad, ¿qué estilo preferís: {', '.join(options)}?")
    return None, dict(accion="sin evidencia", campo="estilo",
                      detalle=f"Para {event}, ¿qué estilo querés llevar: {', '.join(options)}?")


def search(db, request, infer_style=None):
    guides = []
    keywords = []
    occasion, problem = occasion_guide(db, request, infer_style)
    if problem:
        return {}, problem
    for field in ("evento", "estacion", "propias"):
        if field == "evento":
            row = occasion
        else:
            rows = guide_rows(db, field)
            matches = matching_guides(rows, request[field], phrase_only=field == "propias")
            if not matches and field == "propias":
                continue
            if len(matches) != 1:
                labels = ", ".join(dict.fromkeys(row["nombre"] for row in matches or rows))
                return {}, dict(accion="sin evidencia", campo=field,
                                detalle=f"Para {field}, las guías contemplan {labels}. ¿Cuál corresponde a tu pedido?")
            row = matches[0]
        guide = {key: row[key] for key in ("id", "texto", "nombre")}
        guide["campo"] = field
        if row["campo"] == "estilo":
            guide["tipo"] = "estilo general"
        guides.append(guide)
        keywords.append(row["terminos_busqueda"])

    query = " ".join(request.get(key, "") for key in ("evento", "estacion", "propias", "color"))
    query += " " + " ".join(keywords)
    cards = []
    for category in requested_categories(request):
        vector = vectorize(query + " " + category)
        rows = db.execute("SELECT id,texto FROM fichas WHERE categoria MATCH ?", (category,))
        items = [dict(id=row["id"], texto=row["texto"], categoria=category,
                      similitud=round(cosine(vector, vectorize(row["texto"])), 6)) for row in rows]
        if not items:
            return dict(guias=guides, fichas=cards), dict(
                accion="sin evidencia", campo="fichas",
                detalle=f"Faltan fichas de {category} para documentar el conjunto. "
                        "¿Podrías aportar esa prenda o cambiar el pedido?")
        cards.extend(sorted(items, key=lambda item: (-item["similitud"], item["id"])))
    return dict(guias=guides, fichas=cards), None
