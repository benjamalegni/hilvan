"""Class 4: controlled coverage by size and simulated covariate drift."""
import json
import random
from collections import Counter
from contextlib import closing
from itertools import product

from core.assistant import recommend
from core.data import INITIAL_REQUEST, SOURCES_PATH, open_catalog


def coverage():
    guides = json.loads(SOURCES_PATH.read_text())
    events = [g["nombre"] for g in guides if g["campo"] == "evento"]
    seasons = [g["nombre"] for g in guides if g["campo"] == "estacion"]
    budgets = [150000, 280000, 350000]
    by_size = []
    with closing(open_catalog()) as db:
        for size in (46, 48, 50, 52, 54, 56):
            outcomes = Counter()
            for event, season, budget in product(events, seasons, budgets):
                request = INITIAL_REQUEST | dict(evento=event, estacion=season, talle=size, presupuesto=budget)
                result = recommend(db, request)
                outcomes[result.get("campo", result["accion"])] += 1
            n = sum(outcomes.values())
            by_size.append(dict(talle=size, casos=n, recomendaciones=outcomes["recomendar"],
                                tasa=outcomes["recomendar"]/n, resultados=dict(outcomes)))
    rates = [group["tasa"] for group in by_size]
    return dict(presupuestos=budgets, ocasiones=events, estaciones=seasons, por_talle=by_size,
                brecha_puntos_porcentuales=round(100*(max(rates)-min(rates)), 2))


def ks_distance(left, right):
    # Maximum distance between the empirical CDFs, including tied budgets.
    counts_a, counts_b = Counter(left), Counter(right)
    a = b = 0
    distance = 0
    for value in sorted(counts_a.keys() | counts_b.keys()):
        a += counts_a[value]
        b += counts_b[value]
        distance = max(distance, abs(a / len(left) - b / len(right)))
    return distance


def compare_budgets(reference, current, seed):
    observed = ks_distance(reference, current)
    pooled = reference + current
    rng = random.Random(seed)
    trials = 999
    exceedances = 0
    for _ in range(trials):
        rng.shuffle(pooled)
        if ks_distance(pooled[:len(reference)], pooled[len(reference):]) >= observed:
            exceedances += 1
    p = (1 + exceedances) / (trials + 1)
    return dict(n_referencia=len(reference), n_ventana=len(current), D=round(observed, 4),
                p_permutacion=p, alerta=p < .05)


def analyze():
    rng = random.Random(42)
    reference = [rng.randint(15, 35)*10000 for _ in range(100)]
    control = [rng.randint(15, 35)*10000 for _ in range(100)]
    shift = [rng.randint(8, 18)*10000 for _ in range(100)]
    return dict(cobertura=coverage(), drift_simulado=dict(variable="presupuesto", semilla=42,
                control=compare_budgets(reference, control, 42),
                ventana_menor_presupuesto=compare_budgets(reference, shift, 42)))


if __name__ == "__main__":
    print(json.dumps(analyze(), ensure_ascii=False, indent=2))
