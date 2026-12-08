# Probador Hilván

Asistente para una persona que busca saco y, opcionalmente, camisa para un casamiento de noche en verano. Conserva prendas propias, talle, presupuesto y color entre turnos. El catálogo y las tres guías son simulados y provienen del prototipo de vestuario del grupo.

## Abrir el probador

Desde la raíz del repositorio, prepará el entorno con Python 3.14, SQLite con FTS5 y Ollama (probado con 0.34.4).

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r vestuario/requirements.txt
ollama serve
```

Si Ollama ya está activo, usá ese servicio. Desde otra terminal en la raíz, descargá el modelo una vez y arrancá la aplicación.

```sh
ollama pull qwen2.5:3b
.venv/bin/streamlit run vestuario/app.py --server.address 127.0.0.1
```

Abrí [el probador local](http://127.0.0.1:8501). Elegí **Casamiento de verano**, pedí «Mostrame otra opción» y después «Prefiero verde oscuro y ahora tengo hasta 230000 pesos». Para probar una restricción imposible, iniciá una **Nueva conversación** y elegí **Presupuesto ajustado**. Los botones envían texto al mismo modelo que usa el chat. Cada pestaña mantiene su propio pedido y sus recomendaciones vistas.

## Ejecutar desde la terminal

Desde la raíz del repositorio, con Python 3.14 y SQLite con FTS5 (probado con 3.54.1), la demo y la validación usan la biblioteca estándar.

```sh
python3 vestuario/asistente.py --demo
python3 vestuario/validar.py
```

La demo recorre una compra viable, un cambio de color, una baja de presupuesto y una compra imposible. Para elegir los datos, ejecutá `python3 vestuario/asistente.py --campos` y pegá un objeto por línea. Ctrl+D termina la sesión.

```jsonl
{"evento":"casamiento de noche","estacion":"verano","propias":"pantalón negro","talle":50,"presupuesto":280000,"camisa":"M"}
{"color":"verde","presupuesto":230000}
{"color":null,"camisa":null,"talle":56,"presupuesto":120000}
```

Para conversar en lenguaje natural se requiere un servidor Ollama local en el puerto 11434 con un modelo de chat instalado que admita salidas estructuradas. Usá `python3 vestuario/asistente.py --modelo qwen2.5:3b` y escribí un mensaje por línea. El modelo interpreta cambios y el código verifica el pedido.

## Aplicación de los ejemplos de clase

- **structured-outputs.ipynb**. Un esquema JSON limita la salida del modelo a cambios del pedido. Python valida tipos y valores antes de actualizar el estado. El modelo distingue datos ausentes de una solicitud explícita de quitar una restricción.
- **agentic-rag.ipynb**. Adaptamos la decisión entre pedir información, recuperar evidencia y responder. Usamos funciones Python y recuperación léxica SQLite FTS5 para que el catálogo pequeño y la demo se puedan ejecutar localmente. Cada consulta carga catálogo, guías e inventario desde `catalogo.json` y reconstruye el índice en memoria.
- **Faithfulness.ipynb**. Adaptamos la verificación de afirmaciones contra evidencia a comprobaciones automáticas de identificadores, fuentes, talle, unidades, precios y total. El benchmark evalúa el motor desde entradas estructuradas.

```text
Turno → extraer cambios → actualizar contexto → ¿faltan datos? → preguntar
                                             → ¿fuera de cobertura? → informar
                                             → recuperar guías y fichas
                                               → consultar stock, talle y precio
                                               → ordenar combinaciones viables
                                               → recomendar o pedir un cambio
```

Los ocho sacos tienen atributos de compatibilidad tomados del prototipo. Entre los que cumplen las restricciones se prioriza la suma de afinidad con la ocasión y la estación, y se incorpora compatibilidad con pantalón negro cuando se declara esa prenda. Para camisas se prioriza lino si alcanza el presupuesto. Otras prendas propias se conservan en la respuesta, aunque el corpus no puntúa su compatibilidad. La sesión y la base en memoria duran una ejecución. El HTML descargado es una maqueta independiente.

## Evaluación

Los seis casos con entradas, expectativas, salidas observadas y veredictos están en [evaluacion.json](evaluacion.json). En talle 56, con un presupuesto de $120.000, hay un saco de lana de $112.000 pero queda fuera por temporada. Al aplicar las restricciones juntas, el mínimo viable es $134.000. En el caso verde, bajar el presupuesto a $230.000 conserva el saco y cambia la camisa, con un total de $227.900.

Para repetir la validación en lenguaje natural con Ollama activo, ejecutá `python3 vestuario/validar_chat.py`. El archivo [evaluacion_chat.json](evaluacion_chat.json) contiene los mensajes, las extracciones y las decisiones observadas.

En la prueba local con qwen2.5:3b se aprobaron los diez turnos de cinco conversaciones. La prueba detectó que el modelo podía interpretar «pantalón negro» como una preferencia de color para el saco. El flujo comprueba si el color aparece únicamente dentro de la prenda propia antes de aplicarlo como filtro. El benchmark cubre los escenarios documentados y la interpretación puede variar con otras formulaciones.
