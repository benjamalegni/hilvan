"""Hilván fitting room interface. Run with: streamlit run app.py."""
from contextlib import closing
from urllib.error import URLError

import streamlit as st

from core.assistant import QUESTIONS, run_turn
from core.data import open_catalog
from core.interpreter import MODEL

st.set_page_config(page_title="Probador Hilván", page_icon="🧵")
state = st.session_state
if "messages" not in state:
    state.messages, state.request, state.seen = [], {}, []

EXAMPLES = {
    "Casamiento de verano": "Tengo un casamiento de noche en verano. Tengo un pantalón negro, uso saco 50 y camisa M. Puedo gastar hasta 280000 pesos.",
    "Presupuesto ajustado": "Voy a una boda de noche en verano con mi pantalón negro. Busco solo saco en talle 56 por hasta 120000 pesos.",
}


def format_price(number):
    return f"${number:,}".replace(",", ".")


def render_response(result):
    if result["accion"] == "preguntar":
        st.write(QUESTIONS[result["campo"]])
    elif result["accion"] != "recomendar":
        st.write(result["detalle"])
    else:
        st.write(f"Para combinar con tu ropa: {result['propias']}.")
        for product in result["catalogo"]:
            with st.container(border=True):
                st.subheader(product["nombre"])
                st.write(f"Talle {product['talle']} · {format_price(product['precio'])}")
                st.caption(f"{product['id']} · {product['unidades']} unidades disponibles")
        st.metric("Total del catálogo", format_price(result["total"]))
        st.write(result["criterio"])
        with st.expander("Consultar las guías de estilo"):
            for guide in result["guias"]:
                st.write(f"{guide['id']} · {guide['texto']}")


st.title("Probador Hilván")
st.write("Armá tu conjunto con prendas del catálogo y ropa que ya tenés.")
with st.sidebar:
    st.header("Tu pedido")
    for key, value in state.request.items():
        st.text(f"{key.capitalize()} · {format_price(value) if key == 'presupuesto' else value}")
    if not state.request:
        st.caption("Tus preferencias aparecen al empezar la conversación.")
    if st.button("Nueva conversación", disabled=not state.messages):
        state.clear()
        st.rerun()

message = None
if not state.messages:
    st.write("Contame a qué evento vas o probá un caso.")
    for column, (label, example) in zip(st.columns(2), EXAMPLES.items()):
        if column.button(label):
            message = example

for text, result in state.messages:
    st.chat_message("user").text(text)
    with st.chat_message("assistant"):
        render_response(result)

prompt = st.chat_input("Contame qué estás buscando")
if prompt or message:
    message = prompt or message
    try:
        with st.spinner("Consultando tu pedido…"):
            previous = state.messages[-1][1] if state.messages else None
            with closing(open_catalog()) as db:
                turn = run_turn(db, state.request, state.seen, message=message, previous=previous)
    except (ValueError, KeyError, URLError, TimeoutError) as error:
        st.error(f"No se pudo procesar el mensaje. Verificá Ollama y el modelo {MODEL}. {error}")
    else:
        state.request, state.seen = turn["pedido"], turn["vistos"]
        state.messages.append((message, turn["salida"]))
        st.rerun()
