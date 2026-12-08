"""Interfaz de Probador Hilván. Ejecutar con streamlit run vestuario/app.py."""
from contextlib import closing
from urllib.error import URLError

import streamlit as st

from asistente import MODELO, catalogo, interpretar, resolver_turno

st.set_page_config(page_title="Probador Hilván", page_icon="🧵")
ss = st.session_state
if "mensajes" not in ss:
    ss.mensajes, ss.pedido, ss.vistos = [], {}, []

PREGUNTAS = {
    "evento": "¿A qué evento vas y en qué momento del día?",
    "estacion": "¿En qué estación es el evento?",
    "propias": "¿Qué prendas tuyas querés usar?",
    "talle": "¿Qué talle de saco usás?",
    "presupuesto": "¿Cuánto querés gastar como máximo?",
}
EJEMPLOS = {
    "Casamiento de verano": "Tengo un casamiento de noche en verano. Tengo un pantalón negro, uso saco 50 y camisa M. Puedo gastar hasta 280000 pesos.",
    "Presupuesto ajustado": "Voy a una boda de noche en verano con mi pantalón negro. Busco solo saco en talle 56 por hasta 120000 pesos.",
}


def pesos(numero):
    return f"${numero:,}".replace(",", ".")


def respuesta(r):
    if r["accion"] == "preguntar":
        st.write(PREGUNTAS[r["campo"]])
    elif r["accion"] != "recomendar":
        st.write(r["detalle"])
    else:
        st.write(f"Para combinar con tu ropa: {r['propias']}.")
        for p in r["catalogo"]:
            with st.container(border=True):
                st.subheader(p["nombre"])
                st.write(f"Talle {p['talle']} · {pesos(p['precio'])}")
                st.caption(f"{p['id']} · {p['unidades']} unidades disponibles")
        st.metric("Total del catálogo", pesos(r["total"]))
        st.write(r["criterio"])
        with st.expander("Consultar las guías de estilo"):
            for g in r["guias"]:
                st.write(f"{g['id']} · {g['texto']}")


st.title("Probador Hilván")
st.write("Armá tu conjunto con prendas del catálogo y ropa que ya tenés.")
with st.sidebar:
    st.header("Tu pedido")
    for k, v in ss.pedido.items():
        st.text(f"{k.capitalize()} · {pesos(v) if k == 'presupuesto' else v}")
    if not ss.pedido:
        st.caption("Tus preferencias aparecen al empezar la conversación.")
    if st.button("Nueva conversación", disabled=not ss.mensajes):
        ss.clear()
        st.rerun()

mensaje = None
if not ss.mensajes:
    st.write("Contame a qué evento vas o probá un caso.")
    for columna, (etiqueta, ejemplo) in zip(st.columns(2), EJEMPLOS.items()):
        if columna.button(etiqueta):
            mensaje = ejemplo

for texto, resultado in ss.mensajes:
    st.chat_message("user").text(texto)
    with st.chat_message("assistant"):
        respuesta(resultado)

entrada = st.chat_input("Contame qué estás buscando")
if entrada or mensaje:
    mensaje = entrada or mensaje
    try:
        with st.spinner("Consultando tu pedido…"):
            anterior = ss.mensajes[-1][1] if ss.mensajes else None
            cambios = interpretar(MODELO, ss.pedido, mensaje, anterior)
            with closing(catalogo()) as db:
                estado, vistos, resultado = resolver_turno(db, ss.pedido, ss.vistos, cambios)
    except (ValueError, KeyError, URLError, TimeoutError) as error:
        st.error(f"No se pudo procesar el mensaje. Verificá Ollama y el modelo {MODELO}. {error}")
    else:
        ss.pedido, ss.vistos = estado, vistos
        ss.mensajes.append((mensaje, resultado))
        st.rerun()
