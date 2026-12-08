"""Hard constraints and orderings over the same viable set."""
from itertools import product

from .data import color_words, normalize, requested_categories


def read_inventory(db, request, evidence):
    checked = []
    categories = {key: [] for key in requested_categories(request)}
    sources = {guide["campo"]: guide["id"] for guide in evidence["guias"]}
    for card in evidence["fichas"]:
        category = card["categoria"]
        size = str(request["talle"] if category == "saco" else request["camisa"]).strip().upper()
        row = db.execute("""
            SELECT p.*, s.talle, s.unidades, e.valor AS ocasion, t.valor AS temporada,
                   o.valor AS combina, g.bono_lino FROM producto p
            LEFT JOIN afinidad e ON e.producto=p.id AND e.id=?
            LEFT JOIN afinidad t ON t.producto=p.id AND t.id=?
            LEFT JOIN afinidad o ON o.producto=p.id AND o.id=?
            JOIN guia g ON g.id=?
            LEFT JOIN stock s ON s.id=p.id AND s.talle=? WHERE p.id=?
        """, (sources["evento"], sources["estacion"], sources.get("propias"), sources["estacion"], size, card["id"])).fetchone()
        checked.append(dict(id=card["id"], talle=size, precio=row["precio"] if row else None,
                            unidades=row["unidades"] if row else None))
        if row and (category == "camisa" or min(row["ocasion"] or 0, row["temporada"] or 0) >= .5):
            categories[category].append(dict(row) | {"similitud": card["similitud"]})

    return categories, checked


def verify_availability(categories, request, exclude):
    for category, rows in categories.items():
        if not rows:
            return [], dict(accion="aclarar", campo="catalogo",
                            detalle=f"El inventario no ofrece {category} con respaldo para esta ocasión y estación. "
                                    "¿Qué condición del pedido podrías cambiar?")
        field = "talle" if category == "saco" else "camisa"
        size = request[field]
        if category == "saco" or len(categories) == 1:
            excluded = color_words(request.get("sin_color", ""))
            rows = [row for row in rows if normalize(row["color"] or "") not in excluded]
            if not rows:
                return [], dict(accion="aclarar", campo="sin_color",
                                detalle=f"No quedan opciones al excluir {request['sin_color']}. ¿Qué color aceptarías?")
        if (category == "saco" or len(categories) == 1) and request.get("color"):
            words = color_words(request["color"])
            rows = [product for product in rows if normalize(product["color"] or "") in words]
            if not rows:
                return [], dict(accion="aclarar", campo="color",
                                detalle=f"Ninguna opción apta figura en {request['color']}. ¿Qué otro color aceptarías?")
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
    minimum = None
    for combination in product(*categories.values()):
        items = list(combination)
        ids = tuple(item["id"] for item in items)
        if ids in seen_sets or ids[0] in previous_jackets:
            continue
        total = sum(item["precio"] for item in items)
        if total <= request["presupuesto"]:
            options.append(items)
        elif minimum is None or total < minimum:
            minimum = total
    if not options:
        if minimum is not None:
            subject = "La alternativa más económica" if exclude else "La compra más económica"
            problem = dict(accion="aclarar", campo="presupuesto", minimo=minimum,
                           detalle=f"{subject} cuesta ${minimum} y tu presupuesto es de ${request['presupuesto']}. "
                                   f"¿Podés subirlo a ${minimum}?")
            if exclude:
                problem["alternativa_pendiente"] = True
            return [], problem
        return [], dict(accion="aclarar", campo="alternativa",
                        detalle="Ya viste todos los conjuntos compatibles. ¿Qué preferencia aceptarías cambiar?")
    with_new_jacket = [option for option in options if option[0]["id"] not in seen_jackets]
    return with_new_jacket or options, None


def rank_options(options, request):
    rows = []
    for items in options:
        jacket = items[0]
        contributions = {key: jacket[key] for key in ("ocasion", "temporada") if jacket[key] is not None}
        if jacket["combina"] is not None:
            contributions["combina"] = jacket["combina"]
        if items[-1]["id"].startswith("CAM-"):
            contributions["camisa_lino"] = items[-1]["bono_lino"] if "lino" in items[-1]["nombre"].lower() else 0
        rows.append(dict(ids=[item["id"] for item in items], aportes=contributions,
                         puntaje=round(sum(contributions.values()), 4),
                         similitud=round(sum(item["similitud"] for item in items)/len(items), 6)))
    semantic = sorted(rows, key=lambda row: (-row["similitud"], row["ids"]))
    compatible = sorted(rows, key=lambda row: (-row["puntaje"], -row["similitud"], row["ids"]))
    return dict(semantico=[row["ids"] for row in semantic], compatibilidad=compatible)
