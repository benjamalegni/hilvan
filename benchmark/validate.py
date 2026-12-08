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
            for entry, expected in steps:
                for field, value in entry.items():
                    if field == "alternativa":
                        continue
                    if value is None:
                        oracle.pop(field, None)
                    else:
                        oracle[field] = value
                request, seen, output = resolve_turn(db, request, seen, entry)
                if engine == "deepeval":
                    metrics = evaluate(entry, oracle, output, expected)
                else:
                    metrics = {key: fn(output, expected, oracle) for key, fn in METRICS.items()}
                records.append(dict(entrada=entry, esperado=expected, observado=output,
                                    metricas=metrics, aprobado=all(metrics.values()) and request == oracle))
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
    else:
        print(text)
    raise SystemExit(0 if report["aprobados"] == len(CASES) else 1)
