"""Base determinista del asistente de preconsulta para hipertensión."""
import argparse
import csv
import json
import re
import unicodedata
from pathlib import Path

DATOS = Path(__file__).parent / "datos"


def cargar_modelo():
    with (DATOS / "controles.csv").open(encoding="utf-8") as archivo:
        filas = list(csv.DictReader(archivo))
    entrenamiento = [f for f in filas if f["particion"] == "entrenamiento"]
    # Aprender el umbral que minimiza errores. En empate elegir el mayor.
    umbrales = {0} | {int(f["ausencias_previas"]) + 1 for f in entrenamiento}
    def errores(umbral):
        return sum((int(f["ausencias_previas"]) >= umbral) != int(f["no_asistio"])
                   for f in entrenamiento)
    return min(umbrales, key=lambda u: (errores(u), -u))


def tokens(texto):
    normal = unicodedata.normalize("NFKD", texto.casefold())
    palabras = re.findall("[a-z0-9]+", "".join(c for c in normal if not unicodedata.combining(c)))
    return set(palabras) - {"de", "el", "en", "la", "por", "un", "una", "con", "al", "y"}


def recuperar(paciente, motivo):
    notas = json.loads((DATOS / "notas.json").read_text(encoding="utf-8"))
    consulta = tokens(motivo)
    candidatas = [(len(consulta & tokens(n["texto"])), n) for n in notas if n["paciente"] == paciente]
    candidatas.sort(key=lambda par: (-par[0], par[1]["id"]))
    return [n for puntaje, n in candidatas if puntaje][:2]


def preconsulta(paciente, motivo, ausencias):
    faltantes = [campo for campo, valor in (("paciente", paciente), ("motivo", motivo),
                 ("ausencias_previas", ausencias)) if valor is None or str(valor).strip() == ""]
    if faltantes:
        return {"accion": "pedir_datos", "faltantes": faltantes}
    if type(ausencias) is not int or ausencias < 0:
        return {"accion": "corregir_dato", "detalle": "Ingresá un entero mayor o igual a cero para las ausencias previas."}
    notas = recuperar(paciente, motivo)
    return {
        "accion": "resumir", "paciente": paciente,
        "declarado": {"motivo": motivo, "ausencias_previas": ausencias},
        "prediccion_inasistencia": ausencias >= cargar_modelo(),
        "antecedentes": notas, "faltantes": [],
        "observacion": "Antecedentes recuperados." if notas else "Sin antecedentes pertinentes en el corpus.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paciente")
    parser.add_argument("--motivo")
    parser.add_argument("--ausencias", type=int)
    args = parser.parse_args()
    print(json.dumps(preconsulta(args.paciente, args.motivo, args.ausencias), ensure_ascii=False, indent=2))
