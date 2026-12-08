"""From the root: python -m benchmark.validate [--motor python] [--salida file]."""
import argparse
import json
from contextlib import closing
from pathlib import Path

from core.assistant import resolve_turn
from core.data import open_catalog
from benchmark.cases import CASES
from benchmark.rubric import METRICS


def validate(engine):
    if engine == "deepeval":
        from benchmark.deep_eval import evaluate
    cases = []
    with closing(open_catalog()) as db:
        for name, steps in CASES.items():
            request, oracle, seen, records = {}, {}, [], []
            previous = {}
            for entry, expected in steps:
                if "evento" in entry and entry["evento"] != oracle.get("evento"):
                    oracle.pop("estilo", None)
                for field, value in entry.items():
                    if field == "alternativa":
                        continue
                    if value is None:
                        oracle.pop(field, None)
                    else:
                        oracle[field] = value
                request, seen, output = resolve_turn(db, request, seen, entry, previous)
                if engine == "deepeval":
                    metrics = evaluate(entry, oracle, output, expected)
                else:
                    metrics = {key: fn(output, expected, oracle) for key, fn in METRICS.items()}
                context_ok = request == oracle
                records.append(dict(entrada=entry, esperado=expected, observado=output,
                                    pedido_esperado=oracle.copy(), pedido_observado=request, contexto=context_ok,
                                    metricas=metrics, aprobado=all(metrics.values()) and context_ok))
                previous = output
            cases.append(dict(caso=name, turnos=records, aprobado=all(record["aprobado"] for record in records)))
    return dict(motor=engine, casos=cases, aprobados=sum(case["aprobado"] for case in cases))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--motor", choices=["deepeval", "python"], default="deepeval")
    parser.add_argument("--salida", type=Path)
    args = parser.parse_args()
    report = validate(args.motor)
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.salida:
        args.salida.parent.mkdir(parents=True, exist_ok=True)
        args.salida.write_text(text)
        turns = [turn for case in report["casos"] for turn in case["turnos"]]
        passed = sum(turn["aprobado"] for turn in turns)
        print(f"{report['aprobados']}/{len(report['casos'])} casos y {passed}/{len(turns)} turnos aprobados. "
              f"Informe en {args.salida}")
    else:
        print(text)
    raise SystemExit(0 if report["aprobados"] == len(CASES) else 1)
