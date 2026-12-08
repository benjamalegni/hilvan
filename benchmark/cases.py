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
        dict(accion="sin evidencia", campo="evento", menciona=["casamientos", "verano"]))],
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
