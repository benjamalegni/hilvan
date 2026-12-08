"""Hilván fitting room interface. Run with: streamlit run app.py."""
import os
import re
import secrets
from contextlib import closing
from pathlib import Path
from urllib.error import URLError

import streamlit as st
from dotenv import dotenv_values
from pymongo.errors import PyMongoError

from core.assistant import QUESTIONS, run_turn
from core.data import open_catalog
from core.chat_memory import ChatMemory, ConcurrentTurn
from core.interpreter import MODEL

st.set_page_config(page_title="Probador Hilván", page_icon="🧵")


@st.cache_resource
def open_memory(uri):
    return ChatMemory(uri)


def new_conversation():
    st.query_params["chat"] = secrets.token_hex(24)


chat = st.query_params.get("chat", "")
if not re.fullmatch(r"[a-f0-9]{48}", chat):
    new_conversation()
    chat = st.query_params["chat"]

uri = os.environ.get("MONGODB_URI", dotenv_values(Path(__file__).with_name(".env")).get("MONGODB_URI"))
try:
    memory = open_memory(uri)
    history = memory.read(chat)
    conversations = memory.conversations()
except (PyMongoError, ValueError, OSError):
    st.error("No se pudo abrir la memoria del chat. Revisá la configuración y volvé a cargar la página.")
    st.stop()
last = history[-1] if history else {}
request = last.get("pedido", {})
seen = last.get("vistos", [])

EXAMPLES = {
    "Casamiento de verano": "Tengo un casamiento de noche en verano. Tengo un pantalón negro, uso saco 50 y camisa M. Puedo gastar hasta 280000 pesos.",
    "Cena de trabajo": "Tengo una cena de trabajo en invierno. No llevo ropa propia. Uso saco 52 y camisa M. Tengo 350000 pesos.",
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
        ranking = result.get("ranking", {})
        if ranking.get("semantico") and ranking.get("compatibilidad"):
            with st.expander("Comparar la recomendación con la búsqueda semántica"):
                st.caption("Sólo se comparan conjuntos disponibles en tu talle y dentro del presupuesto. "
                           "La similitud es el coseno entre el pedido y las fichas. "
                           "La compatibilidad suma los aportes de las guías.")
                scores = {tuple(row["ids"]): row for row in ranking["compatibilidad"]}
                table = []
                for position, (semantic_ids, compatible) in enumerate(
                        zip(ranking["semantico"], ranking["compatibilidad"]), start=1):
                    table.append({"Puesto": position, "Por similitud": " + ".join(semantic_ids),
                                  "Coseno": scores[tuple(semantic_ids)]["similitud"],
                                  "Por compatibilidad": " + ".join(compatible["ids"]),
                                  "Puntos": compatible["puntaje"]})
                st.dataframe(table, hide_index=True)
                first = ranking["semantico"][0]
                winner = ranking["compatibilidad"][0]
                if first == winner["ids"]:
                    st.write("Ambos métodos eligen el mismo conjunto.")
                else:
                    other = next(row for row in ranking["compatibilidad"] if row["ids"] == first)
                    st.write(f"La búsqueda semántica priorizó {' + '.join(first)}. "
                             f"El conjunto recomendado suma {winner['puntaje']:.2f} puntos de "
                             f"compatibilidad y el primero por similitud suma {other['puntaje']:.2f}.")
                    for feature, value in winner["aportes"].items():
                        delta = value - other["aportes"].get(feature, 0)
                        if abs(delta) > 1e-8:
                            label = {"ocasion": "Ocasión", "temporada": "Estación",
                                     "combina": "Prenda propia", "camisa_lino": "Camisa de lino"}[feature]
                            st.write(f"{label} · {delta:+.2f} puntos de diferencia")
        with st.expander("Consultar las guías de estilo"):
            for guide in result["guias"]:
                st.write(f"{guide['id']} · {guide['texto']}")


st.title("Probador Hilván")
st.write("Armá tu conjunto con prendas del catálogo y ropa que ya tenés.")
with st.sidebar:
    if st.button("Nueva conversación", disabled=not history):
        new_conversation()
        st.rerun()
    with st.expander("Chats anteriores", expanded=True):
        st.caption("Historial compartido de la demo. Cualquier visitante puede abrir y continuar estos chats.")
        if conversations:
            for item in conversations:
                title = " ".join(item["titulo"].split())
                label = title if len(title) <= 60 else title[:57] + "…"
                if st.button(label, key=f"abrir_{item['chat']}", disabled=item["chat"] == chat,
                             help=f"{item['turnos']} turno(s) · {title}", width="stretch"):
                    st.query_params["chat"] = item["chat"]
                    st.rerun()
        else:
            st.caption("Los chats aparecen al guardar el primer turno.")
    st.header("Tu pedido")
    for key, value in request.items():
        st.text(f"{key.capitalize()} · {format_price(value) if key == 'presupuesto' else value}")
    if not request:
        st.caption("Tus preferencias aparecen al empezar la conversación.")

message = None
if not history:
    st.write("¿Para qué ocasión te vestís? Podés escribirla con tus palabras.")
    for column, (label, example) in zip(st.columns(len(EXAMPLES)), EXAMPLES.items()):
        if column.button(label):
            message = example

for record in history:
    st.chat_message("user").text(record["mensaje"])
    with st.chat_message("assistant"):
        render_response(record["salida"])

prompt = st.chat_input("Contame qué estás buscando")
if prompt or message:
    message = prompt or message
    try:
        with st.spinner("Consultando tu pedido…"):
            previous = last.get("salida")
            with closing(open_catalog()) as db:
                turn = run_turn(db, request, seen, message=message, previous=previous)
    except (ValueError, KeyError, URLError, TimeoutError) as error:
        st.error(f"No se pudo procesar el mensaje. Verificá Ollama y el modelo {MODEL}. {error}")
    else:
        try:
            memory.append(chat, len(history) + 1, message, turn)
        except ConcurrentTurn:
            st.warning("Otra pestaña guardó un turno. Recargá la página para leerlo antes de continuar.")
        except (PyMongoError, OSError):
            st.error("No se pudo confirmar el guardado. Recargá la conversación antes de reintentar.")
        else:
            st.rerun()
