"""Expectations fixed against the demo catalog."""
from core.data import INITIAL_REQUEST

TYPICAL = dict(accion="recomendar", ids=["SAC-0388", "CAM-1102"], total=253400)
GREEN = dict(accion="recomendar", ids=["SAC-0451", "CAM-1102"], total=243900)
TIGHT_BUDGET = dict(accion="recomendar", ids=["SAC-0451", "CAM-1150"], total=227900)
CASES = {
    "Boda, primer saco agotado": [(INITIAL_REQUEST, TYPICAL)],
    "Falta talle y se completa": [
        (INITIAL_REQUEST | {"talle": None}, dict(accion="preguntar", campo="talle", menciona=["talle"])),
        ({"talle": 50}, TYPICAL)],
    "Evento fuera del corpus": [(INITIAL_REQUEST | {"evento": "excursión de montaña"},
        dict(accion="sin evidencia", campo="estilo", menciona=["excursión", "estilo"]))],
    "Presupuesto inferior al mínimo viable": [
        (INITIAL_REQUEST | {"talle": 56, "presupuesto": 120000, "camisa": None},
         dict(accion="aclarar", campo="presupuesto", minimo=134000, menciona=["presupuesto", "134000"])),
        ({"presupuesto": 134000}, dict(accion="recomendar", ids=["SAC-0233"], total=134000))],
    "Cambio de color y presupuesto": [(INITIAL_REQUEST, TYPICAL), ({"color": "verde"}, GREEN),
                                      ({"presupuesto": 230000}, TIGHT_BUDGET)],
    "Talle de camisa ausente": [(INITIAL_REQUEST | {"camisa": "XL"},
        dict(accion="aclarar", campo="camisa", menciona=["camisa", "XL"]))],
    "Stock cero en el talle solicitado": [(INITIAL_REQUEST | {"color": "gris"},
        dict(accion="aclarar", campo="stock", menciona=["stock", "50"]))],
    "Alternativas hasta agotarlas": [(INITIAL_REQUEST | {"color": "azul"}, TYPICAL),
        ({"alternativa": True}, dict(accion="recomendar", ids=["SAC-0388", "CAM-1150"], total=237400)),
        ({"alternativa": True}, dict(accion="aclarar", campo="alternativa", menciona=["viste"]))],
    "Otra opción conserva el pedido": [(INITIAL_REQUEST, TYPICAL), ({"alternativa": True}, GREEN)],
    "Prenda propia fuera de la guía de pantalón negro": [(INITIAL_REQUEST | {"propias": "pantalón azul"},
        dict(accion="recomendar", ids=["SAC-0388", "CAM-1102"], total=253400))],
}

# A single conversation changes occasion and season while retaining budget and shirt size.
CASES["Cuatro situaciones con el mismo guardarropa"] = [
    (INITIAL_REQUEST | dict(evento="cumpleaños", estacion="primavera", propias="ninguna", presupuesto=350000),
     dict(accion="recomendar", ids=["SAC-0512", "CAM-1150"], total=148800,
          guias=["GUIA-09", "GUIA-05"], pertinentes=["SAC-0512", "SAC-0390"])),
    (dict(evento="boda de día", estacion="verano"),
     dict(accion="recomendar", ids=["SAC-0512", "CAM-1102"], total=164800,
          guias=["GUIA-08", "GUIA-03"], pertinentes=["SAC-0512", "SAC-0388"])),
    (dict(evento="cena de trabajo", estacion="invierno", talle=52),
     dict(accion="recomendar", ids=["SAC-0187", "CAM-1150"], total=150900,
          guias=["GUIA-10", "GUIA-04"], pertinentes=["SAC-0187"])),
    (dict(evento="graduación", estacion="otoño", talle=50),
     dict(accion="recomendar", ids=["SAC-0602", "CAM-1150"], total=297900,
          guias=["GUIA-11", "GUIA-06"], pertinentes=["SAC-0451", "SAC-0602"])),
]
CASES["Boda sin horario"] = [(INITIAL_REQUEST | dict(evento="boda"),
    dict(accion="sin evidencia", campo="evento", menciona=["casamiento de día", "casamiento de noche"]))]
CASES["Estación sin cobertura"] = [(INITIAL_REQUEST | dict(estacion="desconocida"),
    dict(accion="sin evidencia", campo="estacion", menciona=["invierno", "verano"]))]

CASES["Otra opción junto con un aumento del presupuesto"] = [
    (INITIAL_REQUEST, TYPICAL),
    (dict(alternativa=True, presupuesto=290000), GREEN),
]

CASES["Ocasión libre con aclaración de estilo"] = [
    (INITIAL_REQUEST | dict(evento="inauguración de una biblioteca"),
     dict(accion="sin evidencia", campo="estilo", menciona=["biblioteca", "estilo"])),
    (dict(estilo="elegante sport"),
     GREEN | dict(guias=["EST-03", "GUIA-03"], pertinentes=["SAC-0451", "SAC-0388"])),
]
CASES["Estilo explícito en una ocasión inédita"] = [
    (INITIAL_REQUEST | dict(evento="reencuentro informal con mis primos"),
     GREEN | dict(guias=["EST-02", "GUIA-03"], pertinentes=["SAC-0512", "SAC-0390"])),
]

CASES["Camisa pedida sin talle"] = [
    (INITIAL_REQUEST | dict(compra="conjunto", camisa=None),
     dict(accion="preguntar", campo="camisa", menciona=["talle", "camisa"])),
    ({"camisa": "M"}, TYPICAL),
]
CASES["Saco propio y compra sólo de camisa"] = [
    (INITIAL_REQUEST | dict(compra="camisa", talle=None, presupuesto=60000,
                            propias="saco azul y pantalón negro"),
     dict(accion="recomendar", ids=["CAM-1102"], total=54900, pertinentes=["CAM-1102", "CAM-1150"])),
]
CASES["Color excluido"] = [
    (INITIAL_REQUEST | dict(compra="saco", camisa=None, sin_color="azul"),
     dict(accion="recomendar", ids=["SAC-0451"], total=189000)),
]

CASES["Alternativa disponible al aceptar un nuevo tope"] = [
    (INITIAL_REQUEST | dict(color="azul", presupuesto=237400),
     dict(accion="recomendar", ids=["SAC-0388", "CAM-1150"], total=237400)),
    (dict(alternativa=True),
     dict(accion="aclarar", campo="presupuesto", minimo=253400, menciona=["alternativa", "253400"])),
    (dict(presupuesto=253400), TYPICAL),
    (dict(alternativa=True), dict(accion="aclarar", campo="alternativa", menciona=["viste"])),
]
CASES["Un cambio de evento reemplaza el código anterior"] = [
    (INITIAL_REQUEST | dict(evento="inauguración de biblioteca", estilo="elegante sport"),
     GREEN | dict(guias=["EST-03", "GUIA-03"], pertinentes=["SAC-0451", "SAC-0388"])),
    (dict(evento="casamiento de noche"), TYPICAL),
]
CASES["Compra fuera de catálogo"] = [
    (dict(compra="otra"), dict(accion="sin evidencia", campo="compra", menciona=["sacos", "camisas"])),
]
