"""Evalúa el flujo y el clasificador con expectativas fijadas a mano."""
import csv
import json
from asistente import DATOS, cargar_modelo, preconsulta

casos = [
    ("típico", ("P01", "Control de presión", 2), {"accion": "resumir", "ids": ["N01"], "prediccion_inasistencia": True}),
    ("dato faltante", ("P01", "Hipertensión", None), {"accion": "pedir_datos", "faltantes": ["ausencias_previas"]}),
    ("sin evidencia", ("P01", "Cefalea", 0), {"accion": "resumir", "ids": [], "prediccion_inasistencia": False,
     "observacion": "Sin antecedentes pertinentes en el corpus."}),
    ("dato inválido", ("P02", "Hipertensión", -1), {"accion": "corregir_dato"}),
    ("aislamiento", ("P02", "Control de presión", 1), {"accion": "resumir", "ids": ["N03"], "prediccion_inasistencia": False}),
]


def evaluar():
    resultados = []
    for nombre, entrada, esperado in casos:
        salida = preconsulta(*entrada)
        comparables = dict(salida, ids=[n["id"] for n in salida.get("antecedentes", [])])
        correcto = all(comparables.get(k) == v for k, v in esperado.items())
        resultados.append(dict(caso=nombre, entrada=entrada, esperado=esperado, observado=salida, aprobado=correcto))
    with (DATOS / "controles.csv").open(encoding="utf-8") as archivo:
        prueba = [f for f in csv.DictReader(archivo) if f["particion"] == "evaluacion"]
    umbral = cargar_modelo()
    aciertos = sum((int(f["ausencias_previas"]) >= umbral) == int(f["no_asistio"]) for f in prueba)
    print(json.dumps(dict(casos=resultados, umbral=umbral, n_evaluacion=len(prueba),
                          exactitud=aciertos / len(prueba)), indent=2, ensure_ascii=False))
    return all(r["aprobado"] for r in resultados)


if __name__ == "__main__":
    raise SystemExit(0 if evaluar() else 1)
