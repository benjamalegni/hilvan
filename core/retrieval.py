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


def search(db, request):
    guides = []
    keywords = []
    for field in ("evento", "estacion", "propias"):
        tokens = re.findall(r"\w+", normalize(request[field]))
        words = set(tokens)
        phrase = " " + " ".join(tokens) + " "
        rows = db.execute("""SELECT g.id, g.texto, g.campo, g.nombre, g.terminos_busqueda, a.alias
                             FROM guia g JOIN alias_guia a USING(id) WHERE g.campo=?""", (field,))
        matches = {row["id"]: {key: row[key] for key in ("id", "texto", "campo", "nombre", "terminos_busqueda")}
                   for row in rows if (f" {row['alias']} " in phrase if field == "propias"
                                       else set(row["alias"].split()) <= words)}
        if not matches and field == "propias":
            continue
        if len(matches) != 1:
            labels = [row["nombre"] for row in matches.values()] or [
                row["nombre"] for row in db.execute("SELECT nombre FROM guia WHERE campo=?", (field,))]
            return {}, dict(accion="sin evidencia", campo=field,
                            detalle=f"Para {field}, las guías contemplan {', '.join(labels)}. "
                                    "¿Cuál de esas opciones corresponde a tu pedido?")
        guide = next(iter(matches.values()))
        keywords.append(guide.pop("terminos_busqueda"))
        guides.append(guide)

    query = " ".join(request.get(key, "") for key in ("evento", "estacion", "propias", "color"))
    query += " " + " ".join(keywords)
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
