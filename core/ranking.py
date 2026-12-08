"""Hard constraints and orderings over the same viable set."""
from itertools import product

from .data import normalize
from .retrieval import has_black_pants


def verify_availability(db, request, evidence, exclude):
    categories = {"saco": [], "camisa": []}
    for card in evidence["fichas"]:
        category = card["categoria"]
        size = str(request["talle"] if category == "saco" else request["camisa"]).strip().upper()
        row = db.execute("""
            SELECT p.*, s.talle, s.unidades FROM producto p
            LEFT JOIN stock s ON s.id=p.id AND s.talle=? WHERE p.id=?
        """, (size, card["id"])).fetchone()
        if row and (category == "camisa" or min(row["ocasion"], row["temporada"]) >= .5):
            categories[category].append(dict(row) | {"similitud": card["similitud"]})

    for category, rows in categories.items():
        if category == "camisa" and "camisa" not in request:
            continue
        if not rows:
            return [], dict(accion="aclarar", campo="catalogo",
                            detalle=f"El inventario no ofrece {category} con respaldo para esta ocasión y estación. "
                                    "¿Qué condición del pedido podrías cambiar?")
        field = "talle" if category == "saco" else "camisa"
        size = request[field]
        if category == "saco" and request.get("color"):
            words = normalize(request["color"]).split()
            rows = [product for product in rows if normalize(product["color"]) in words]
            if not rows:
                return [], dict(accion="aclarar", campo="color",
                                detalle=f"Ningún saco apto figura en {request['color']}. ¿Qué otro color aceptarías?")
        in_size = [product for product in rows if product["talle"] is not None]
        if not in_size:
            return [], dict(accion="aclarar", campo=field, detalle=(
                f"No hay {category} en talle {size} con tus preferencias. ¿Qué talle o preferencia podrías cambiar?"))
        categories[category] = [product for product in in_size if product["unidades"] > 0]
        if not categories[category]:
            return [], dict(accion="aclarar", campo="stock", detalle=(
                f"Se agotó el stock de {category} en talle {size} con tus preferencias. ¿Qué preferencia podrías cambiar?"))

    # Old sessions stored only the ID of a seen jacket.
    previous_jackets = {value for value in exclude if isinstance(value, str)}
    seen_sets = {tuple(value) for value in exclude if isinstance(value, (tuple, list)) and value}
    seen_jackets = {ids[0] for ids in seen_sets} | previous_jackets
    options = []
    totals = []
    for jacket, shirt in product(categories["saco"], categories["camisa"] or [None]):
        items = [jacket, shirt] if shirt else [jacket]
        total = sum(item["precio"] for item in items)
        totals.append(total)
        ids = tuple(item["id"] for item in items)
        if total <= request["presupuesto"] and ids not in seen_sets and ids[0] not in previous_jackets:
            options.append(items)
    if min(totals) > request["presupuesto"]:
        minimum = min(totals)
        return [], dict(accion="aclarar", campo="presupuesto", minimo=minimum,
                        detalle=f"El presupuesto es de ${request['presupuesto']}. ¿Podés subirlo a ${minimum}?")
    if not options:
        return [], dict(accion="aclarar", campo="alternativa",
                        detalle="Ya viste todos los conjuntos compatibles. ¿Qué preferencia aceptarías cambiar?")
    with_new_jacket = [option for option in options if option[0]["id"] not in seen_jackets]
    return with_new_jacket or options, None


def rank_options(options, request):
    rows = []
    for items in options:
        jacket = items[0]
        contributions = {key: jacket[key] for key in ("ocasion", "temporada")}
        if has_black_pants(request):
            contributions["combina"] = jacket["combina"]
        if len(items) == 2:
            contributions["camisa_lino"] = .02 if "lino" in items[1]["nombre"].lower() else 0
        rows.append(dict(ids=[item["id"] for item in items], aportes=contributions,
                         puntaje=round(sum(contributions.values()), 4),
                         similitud=round(sum(item["similitud"] for item in items)/len(items), 6)))
    semantic = sorted(rows, key=lambda row: (-row["similitud"], row["ids"]))
    compatible = sorted(rows, key=lambda row: (-row["puntaje"], -row["similitud"], row["ids"]))
    return dict(semantico=[row["ids"] for row in semantic], compatibilidad=compatible)
