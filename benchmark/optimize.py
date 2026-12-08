"""Multi-objective genetic optimization of the alternative-intent prompt."""
import argparse
import hashlib
import json
import random
from pathlib import Path

from core.interpreter import MODEL, PROMPTS_DIR, classify_alternative
from core.local_model import load_gguf

BASE_PROMPT = (PROMPTS_DIR / "alternative.txt").read_text().strip()
GENES = [
    "Ya recibió una recomendación y quiere ver una distinta: true.",
    "«¿Tenés algo más?» y «otra opción, por favor» son true.",
    "Cambiar solamente color, presupuesto o talle es false.",
    "Conservar o rechazar explícitamente otra opción es false.",
]
DEVELOPMENT = [
    ("Ese saco no me convence, mostrame otro.", True), ("¿Qué más hay para elegir?", True),
    ("Busquemos una opción distinta.", True), ("Pasemos al siguiente modelo.", True),
    ("Ahora quiero talle 48.", False), ("Me quedo con ese, gracias.", False),
    ("No quiero otra opción.", False), ("El límite ahora es de 190000 pesos.", False),
]
HOLDOUT = [
    ("¿Hay algún modelo diferente para ver?", True), ("Quiero ver el siguiente.", True),
    ("Dejemos el mismo saco y cambiemos la camisa a M.", False), ("Mi tope son doscientos mil pesos.", False),
]


def prompt_for(genome):
    return " ".join([BASE_PROMPT, *(text for index, text in enumerate(GENES) if genome & (1 << index))])


def measure(classify, prompt, examples):
    predictions = [classify(prompt, text) for text, _ in examples]
    hits = [sum(prediction == label for prediction, (_, label) in zip(predictions, examples) if label == target)
            for target in (True, False)]
    return tuple(hits + [-len(prompt)]), predictions


def pareto_frontier(scores):
    def dominates(a, b):
        return all(x >= y for x, y in zip(a, b)) and a != b
    return sorted(genome for genome, value in scores.items()
                  if not any(dominates(other, value) for other in scores.values()))


def optimize(classify, backend):
    rng = random.Random(42)
    population = {0, 1, 2, 4, 8}
    scores, generations = {}, []
    for _ in range(3):
        for genome in sorted(population - scores.keys()):
            scores[genome], _ = measure(classify, prompt_for(genome), DEVELOPMENT)
        parents = pareto_frontier(scores)
        generations.append({"evaluados": sorted(population), "frontera": parents})
        population = set()
        for _ in range(8):
            a, b = rng.choices(parents, k=2)
            mask = rng.randrange(1 << len(GENES))
            child = (a & mask) | (b & ~mask)
            population.add(child ^ (1 << rng.randrange(len(GENES))))

    def priority(genome):
        positives, negatives, brevity = scores[genome]
        return min(positives, negatives), positives + negatives, brevity, -genome

    winner = max(pareto_frontier(scores), key=priority)
    prompt = prompt_for(winner)
    holdout = {}
    for label, candidate in (("base", BASE_PROMPT), ("seleccionado", prompt)):
        _, predictions = measure(classify, candidate, HOLDOUT)
        holdout[label] = [dict(texto=text, esperado=label_value, observado=prediction)
                          for (text, label_value), prediction in zip(HOLDOUT, predictions)]
    return dict(modelo=MODEL, backend=backend, semilla=42, desarrollo=DEVELOPMENT,
                genes=GENES, generaciones=generations, objetivos=["aciertos positivos", "aciertos negativos", "-caracteres"],
                scores=scores, ganador=winner, prompt=prompt, reserva=holdout)


def save(report, destination):
    temporary = destination.with_suffix(".tmp")
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gguf", type=Path, help="Local Qwen2.5 3B Instruct file, requires llama-cpp-python")
    parser.add_argument("--salida", type=Path, default=PROMPTS_DIR / "selected.json")
    args = parser.parse_args()
    if args.gguf:
        respond = load_gguf(args.gguf)

        def classify(prompt, text):
            return respond(prompt, text, {"type": "boolean"})

        with args.gguf.open("rb") as file:
            backend = "llama.cpp CPU, GGUF SHA-256 " + hashlib.file_digest(file, "sha256").hexdigest()
    else:
        def classify(prompt, text):
            return classify_alternative(MODEL, prompt, text)

        backend = "Ollama, temperatura 0"
    report = optimize(classify, backend)
    save(report, args.salida)
    print(f"Genoma seleccionado {report['ganador']}. Informe en {args.salida}")
