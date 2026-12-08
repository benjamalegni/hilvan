"""Controlled coverage by size and simulated budget drift."""
import json
import random
from collections import Counter
from contextlib import closing
from itertools import product

from core.assistant import recommend
from core.data import CATALOG_PATH, INITIAL_REQUEST, SOURCES_PATH, open_catalog

# Fixed comparison group. A size with no stock (54 in the demo) must still be measured.
JACKET_SIZES = (46, 48, 50, 52, 54, 56)
WINDOW_SIZE = 100
PERMUTATIONS = 999
ALPHA = 0.05
SEED = 42


def coverage_budgets(catalog):
    """Use the price extremes of stocked jacket + shirt pairs and the demo user's cap."""
    jacket_prices = [item["price"] for item in catalog["sacos"]
                     if any(item["stock"].get(str(size), 0) > 0 for size in JACKET_SIZES)]
    shirt_prices = [item["price"] for item in catalog["camisas"]
                    if item["stock"].get(INITIAL_REQUEST["camisa"], 0) > 0]
    limits = {INITIAL_REQUEST["presupuesto"]}
    if jacket_prices and shirt_prices:
        limits.update((min(jacket_prices) + min(shirt_prices), max(jacket_prices) + max(shirt_prices)))
    return sorted(limits)


def coverage():
    guides = json.loads(SOURCES_PATH.read_text())
    events = [g["nombre"] for g in guides if g["campo"] == "evento"]
    seasons = [g["nombre"] for g in guides if g["campo"] == "estacion"]
    budgets = coverage_budgets(json.loads(CATALOG_PATH.read_text()))
    by_size = []
    with closing(open_catalog()) as db:
        for size in JACKET_SIZES:
            outcomes = Counter()
            for event, season, budget in product(events, seasons, budgets):
                request = INITIAL_REQUEST | dict(evento=event, estacion=season, talle=size, presupuesto=budget)
                result = recommend(db, request)
                outcomes[result.get("campo", result["accion"])] += 1
            n = sum(outcomes.values())
            by_size.append(dict(talle=size, casos=n, recomendaciones=outcomes["recomendar"],
                                tasa=outcomes["recomendar"]/n, resultados=dict(outcomes)))
    rates = [group["tasa"] for group in by_size]
    return dict(presupuestos=budgets, ocasiones=events, estaciones=seasons,
                prenda_propia=INITIAL_REQUEST["propias"], talle_camisa=INITIAL_REQUEST["camisa"], por_talle=by_size,
                brecha_puntos_porcentuales=round(100*(max(rates)-min(rates)), 2))


def ks_distance(left, right):
    # Compare integer numerators so permutations tied with the observation count as ties.
    if not left or not right:
        raise ValueError("Cada ventana necesita al menos un presupuesto.")
    counts_a, counts_b = Counter(left), Counter(right)
    a = b = 0
    distance = 0
    for value in sorted(counts_a.keys() | counts_b.keys()):
        a += counts_a[value]
        b += counts_b[value]
        distance = max(distance, abs(a * len(right) - b * len(left)))
    return distance / (len(left) * len(right))


def compare_budgets(reference, current, seed):
    observed = ks_distance(reference, current)
    pooled = reference + current
    rng = random.Random(seed)
    exceedances = 0
    for _ in range(PERMUTATIONS):
        rng.shuffle(pooled)
        if ks_distance(pooled[:len(reference)], pooled[len(reference):]) >= observed:
            exceedances += 1
    p = (1 + exceedances) / (PERMUTATIONS + 1)
    return dict(n_referencia=len(reference), n_ventana=len(current), D=round(observed, 4),
                p_permutacion=p, alerta=p < ALPHA)


def analyze():
    rng = random.Random(SEED)
    normal_budgets = range(150_000, 350_000 + 1, 10_000)
    lower_budgets = range(80_000, 180_000 + 1, 10_000)
    reference = [rng.choice(normal_budgets) for _ in range(WINDOW_SIZE)]
    control = [rng.choice(normal_budgets) for _ in range(WINDOW_SIZE)]
    shift = [rng.choice(lower_budgets) for _ in range(WINDOW_SIZE)]
    return dict(cobertura=coverage(), drift_simulado=dict(variable="presupuesto", semilla=SEED,
                permutaciones=PERMUTATIONS, umbral=ALPHA,
                control=compare_budgets(reference, control, SEED),
                ventana_menor_presupuesto=compare_budgets(reference, shift, SEED)))


if __name__ == "__main__":
    print(json.dumps(analyze(), ensure_ascii=False, indent=2))
