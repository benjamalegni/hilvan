# Probador Hilván

Trabajo práctico de Aplicaciones con agentes, LLMs y RAG · Módulo 6 · Tema 2, asistente de vestuario

**Integrante:** Luka Benjamin Malegni.

Asistente conversacional en español para quien busca qué ponerse en una ocasión determinada. La persona describe el evento con sus propias palabras e indica en qué estación tendrá lugar. Combina ropa propia con prendas del catálogo de demostración. Informa cuánto costaría la compra en pesos argentinos y qué guía, ficha y fila de inventario respaldan la elección. Si falta información o el conjunto excede el presupuesto, termina el turno con una pregunta.

## Informe breve y evidencias

**Problema y usuarios.** Una persona que prepara un conjunto para una ocasión necesita saber qué combina con su ropa y qué puede comprar en su talle y presupuesto. Hilván conserva el pedido entre turnos y permite verificar cada compra propuesta por ID, precio y unidades disponibles.

**Alcance y fuentes.** El prototipo combina ropa propia con ocho sacos y dos camisas de un inventario simulado en pesos argentinos. Trece guías editoriales respaldan la ocasión, la estación y la combinación. Las ocasiones se describen libremente. Si faltan datos o el catálogo resulta insuficiente, el asistente pide una aclaración. [Inventario](data/catalog.json) · [Guías](data/sources.json)

**Decisiones.** LangGraph dirige las preguntas, la recuperación, la verificación y el ordenamiento. Qwen interpreta lenguaje libre y selecciona una cita entre las guías recuperadas. SQLite comprueba los candidatos contra el inventario antes de ordenar. Streamlit guarda el historial en disco o, con una URI configurada, en Atlas. Al retomar una sesión y pedir otra opción, el asistente conserva las preferencias. [Diagrama y pasos del flujo](#qué-hace-cada-paso-de-langgraph) · [Prueba de persistencia](#memoria-del-chat-para-la-cátedra)

| Evaluación | Resultado observado | Archivos para reproducirla |
|---|---|---|
| Restricciones, fuentes y decisiones | 22 casos y 39 turnos aprobados. Un pedido viable costó $253.400. Otro requirió subir el presupuesto a $134.000. Se comprobó el stock de cada ficha consultada. | [Casos](benchmark/cases.py) · [Rúbrica](benchmark/rubric.py) · [Resultados por turno](reports/evaluation_deepeval.json) |
| Conversación con Qwen | 21 turnos aprobados en once conversaciones. Ante un tope de $230.000, el asistente encontró una alternativa a $243.900, pidió permiso y esperó la confirmación antes de recomendarla. | [Prueba](benchmark/validate_chat.py) · [Mensajes y salidas](reports/chat_evaluation.json) |
| Compatibilidad y explicación | En la boda de verano, el bono de lino de 0,02 hizo subir la camisa CAM-1102 del segundo al primer puesto entre los conjuntos viables. | [Análisis](benchmark/analyze.py) · [Comparación](reports/comparison.json) |
| Cobertura y drift | De 60 pedidos por talle, hubo 55 recomendaciones en 52 y ninguna en 54. El detector alertó en la ventana simulada de presupuestos menores y el control quedó sin alerta. | [Experimento](benchmark/coverage_drift.py) · [Mediciones](reports/coverage_drift.json) |

**Limitaciones.** El inventario es una foto de demostración y no permite reservar stock. Los puntajes reflejan criterios editoriales. El análisis por talle mide cobertura del catálogo. Evaluar fairness demográfica requeriría datos de usuarios y decisiones reales. Las ventanas de drift son sintéticas y el chat libre depende del modelo local. [Comandos de validación](#evaluación-y-optimización-del-prompt)

## Estructura

```text
app.py                  Interfaz Streamlit
core/                   Paquete de la aplicación
  assistant.py          Grafo LangGraph y CLI
  data.py               Catálogo SQLite/FTS5 y validación de preferencias
  interpreter.py        Extracción estructurada con Ollama
  local_model.py        Backend opcional llama.cpp
  memory.py             Persistencia clave-valor con dbm
  chat_memory.py        Historial de Streamlit en MongoDB Atlas o en disco
  ranking.py            Restricciones, compatibilidad y ordenamientos
  retrieval.py          Recuperación de guías y fichas
data/                   Corpus e inventario de demostración
prompts/                Prompts base, alternativas y prompt optimizado
benchmark/              Validación, análisis y optimización
reports/                Salidas de evaluación versionadas
```

Los nombres de módulos, funciones y clases están en inglés. Las claves del dominio, los prompts y las salidas de evaluación se mantienen en español para conservar el contrato de datos y los artefactos existentes.

## Probar el flujo

Cloná el repositorio con `git clone https://github.com/benjamalegni/hilvan.git` y entrá con `cd hilvan`. Si recibiste el ZIP, descomprimilo y entrá en `tp-modulo-6/`. Ejecutá los comandos desde la raíz. El entorno de prueba usa Linux, Python 3.14.10 y SQLite con FTS5. En Python 3.14, pip puede necesitar un compilador de C y las cabeceras de Python para construir `zstandard`. La instalación inicial requiere acceso a PyPI. [Versiones de las bibliotecas](requirements.txt)

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m core.assistant --demo
```

La demo carga los JSON, construye el índice en memoria y ejecuta cinco turnos preparados sin credenciales ni servicios externos. En el primero recomienda SAC-0388 y CAM-1102 por $253.400. En el último explica por qué el tope de $120.000 resulta insuficiente.

Para el chat libre, **Ollama** debe servir `qwen2.5:3b` en `127.0.0.1:11434`. Iniciá `ollama serve` si hace falta. Desde otra terminal, con el entorno activado, ejecutá los siguientes comandos. En un clon nuevo, Streamlit guarda el historial en disco por defecto.

```sh
ollama pull qwen2.5:3b
streamlit run app.py --server.address 127.0.0.1
```

Abrí [el probador](http://127.0.0.1:8501). Para ver una conversación preparada con el modelo y la decisión de cada turno, ejecutá `python -m core.assistant --demo-chat`. Para escribir tus propios mensajes en la terminal, usá `python -m core.assistant --modelo qwen2.5:3b --sesion prueba`, un mensaje por línea.

Si tu copia ya tiene un `.env` de Atlas, podés probar el historial en disco con `MONGODB_URI= streamlit run app.py --server.address 127.0.0.1`.

| Prueba | Qué ingresar | Qué observar |
|---|---|---|
| Compra viable | «Tengo un casamiento de noche en verano. Tengo un pantalón negro, uso saco 50 y camisa M. Puedo gastar hasta 280000 pesos.» | Saco SAC-0388, camisa CAM-1102 y total de $253.400. El pantalón propio queda fuera de la suma. |
| Continuación | «Mostrame otra opción». Luego «Prefiero verde oscuro y ahora tengo hasta 230000 pesos». | Conserva talle, ocasión y prendas propias. Para el nuevo tope, el conjunto verde cuesta $227.900. |
| Cena de trabajo | «Tengo una cena de trabajo en invierno. No llevo ropa propia. Uso saco 52 y camisa M. Tengo $350.000». | Saco de lana gris SAC-0187 y camisa CAM-1150 por $150.900. |
| Presupuesto imposible | En una conversación nueva, «Voy a una boda de noche en verano con mi pantalón negro. Busco solo saco en talle 56 por hasta 120000 pesos». | Explica que el mínimo es $134.000 y pregunta si se acepta. |
| Ocasión libre | «Voy a la inauguración de una biblioteca en verano. El código es elegante sport. Tengo pantalón negro, uso saco 50 y camisa M y puedo gastar $280.000». | Conserva la ocasión y explica la recomendación con la guía de elegante sport. |
| Cobertura insuficiente | Cambiar el evento a una excursión de montaña. | Pide precisar el estilo o explica el alcance del catálogo si se requiere ropa técnica. |

## Qué hace cada paso de LangGraph

```mermaid
flowchart TD
    I[Identificar y actualizar preferencias] -->|Pedido completo| R[Recuperar guías y fichas]
    I -->|Dato faltante| P[Presentar resultado o pregunta]
    R -->|Hay evidencia| V[Verificar disponibilidad en SQLite]
    R -->|Falta evidencia| P
    V -->|Hay combinaciones viables| O[Ordenar candidatos]
    V -->|Restricción incumplida| P
    O --> P
    P --> F[Fin del turno]
```

1. **Identificar.** En chat, Qwen extrae un parche JSON con evento, estación, prendas propias, talle de saco, talle de camisa, presupuesto y color. Cuando ya hay contexto, el prompt de intención distingue los pedidos de alternativa. Si el mensaje sólo pide otra opción, el grafo conserva todas las restricciones. Los pedidos compuestos también pasan por la extracción de cambios. Python valida el parche, mantiene los campos omitidos y quita las condiciones canceladas explícitamente. En modo estructurado el parche lo aporta el usuario. Una pregunta dirigida resuelve el primer dato obligatorio faltante.
2. **Recuperar.** Comprueba la cobertura de la ocasión y elige las guías de evento, estación y prenda propia por sus alias en SQLite. Busca fichas de saco y, cuando se pide, de camisa. Ordena por similitud con el pedido y guarda textos e identificadores en el estado. La ausencia de una guía necesaria o de fichas dispara una aclaración.
3. **Verificar.** Consulta cada ID recuperado y el talle solicitado en las tablas SQLite `producto` y `stock`. Un saco requiere afinidad de ocasión y temporada de al menos 0,5. La preferencia o exclusión de color se aplica al saco del conjunto o a la única prenda solicitada. Para cada variante comprueba unidades positivas. Combina las categorías pedidas y compara la suma de precios con el presupuesto. Si se pide otra opción, calcula el mínimo entre las combinaciones aún no mostradas para ese pedido. También distingue un talle ausente de uno agotado.
4. **Ordenar.** Calcula dos órdenes sobre exactamente las mismas combinaciones elegibles. En pedidos de alternativa, incluso si se amplía el presupuesto en el mismo turno, excluye los conjuntos vistos y prioriza cambiar de saco. Si sólo quedan variantes con el mismo saco, las ofrece antes de preguntar si se acepta cambiar alguna condición.
5. **Presentar.** Devuelve por separado la prenda propia y los productos a comprar, con ID, talle, precio, stock, total, guías, fichas y aportes al puntaje. El texto comercial se construye con los valores verificados. Sólo registra el conjunto como visto después de una recomendación. Una aclaración conserva el contexto para el turno siguiente. Si el usuario responde «sí» al único mínimo propuesto, se aplica ese importe y se vuelve a verificar la compra.

LangGraph implementa el grafo compilado, el estado tipado y las ramas. LangChain Core aporta la configuración de ejecución que entrega el modelo y la conexión a las herramientas. La API local de Ollama ya admite un esquema JSON, por lo que se llama directamente desde Python. El alcance y las herramientas son conocidos de antemano y se resuelven con un solo grafo. [Implementación](core/assistant.py) · [Referencia de StateGraph](https://reference.langchain.com/python/langgraph/graph/state/StateGraph)

## Corpus, recuperación y almacenamiento

El catálogo **simulado** proviene del prototipo de vestuario del proyecto. Contiene ocho fichas de saco, dos de camisa, precios enteros en ARS y existencias por talle. Los identificadores permiten volver a la ficha y al stock. [Datos originales](data/catalog.json)

Las trece guías editoriales simuladas viven en [data/sources.json](data/sources.json). Cinco tratan ocasiones específicas, tres describen códigos de vestimenta, cuatro describen estaciones y una trata la combinación con pantalón negro. Cada registro contiene texto citable, alias y afinidades por saco. Los eventos se ingresan libremente. Si hay una guía específica, se usa esa fuente. Un código de vestimenta explícito tiene prioridad. Para una ocasión nueva sin código explícito, el chat consulta a Qwen para elegir una guía general o pedir precisión. En el flujo estructurado sin modelo se solicita el estilo si el texto no lo identifica. La respuesta indica cuándo se usó una guía general. El catálogo cubre sacos y camisas; una actividad que requiera equipo especializado puede quedar sin recomendación.

La estrategia adapta las diapositivas de **Módulo 6, clase 2, Bases NoSQL y RAG**, en particular los fragmentos identificables, el filtrado por metadatos, la similitud vectorial, el reordenamiento y la memoria clave-valor. FTS5 filtra por categoría. El buscador representa consulta y ficha con palabras normalizadas de peso 1 y conceptos de peso 2, como frescura, formalidad y tonos oscuros. Por ejemplo, «verano» y «tropical» activan el concepto de frescura. Ordena por coseno. El vocabulario de dominio es explícito y no requiere un modelo de embeddings descargable. El corpus es lo bastante pequeño para conservar todas las fichas de la categoría. Truncar antes del chequeo de stock podría descartar la única compra viable. El campo histórico `sem` del prototipo no interviene en la comparación. [Recuperador](core/retrieval.py)

SQLite crea las tablas e índices FTS5 en memoria y los carga desde ambos archivos JSON al abrir el catálogo. La producción de la respuesta siempre consulta los datos estructurados del turno. Es una foto de inventario académico, sin reservas ni sincronización con un comercio. [Carga y esquema](core/data.py)

La CLI implementa **persistencia NoSQL** con `dbm.dumb`, un almacén clave-valor de la biblioteca estándar. `--sesion ana` lee y escribe un documento JSON bajo la clave `ana` en `.hilvan/`. Guarda preferencias, combinaciones vistas y aclaración pendiente, incluido el mínimo ofrecido. Un bloqueo de archivo serializa la lectura, el turno y la escritura entre procesos en Linux. [Almacén de sesiones](core/memory.py)

Para comprobar la persistencia con dos procesos distintos, ejecutá estos dos comandos en orden.

```sh
echo '{"evento":"boda de noche","estacion":"verano","propias":"pantalón negro","talle":50,"presupuesto":280000,"camisa":"M"}' | python -m core.assistant --campos --sesion ana
echo '{"alternativa":true}' | python -m core.assistant --campos --sesion ana
```

Con una clave nueva, los sacos observados son SAC-0388 y SAC-0451. Otra clave empieza preguntando el evento.

## Memoria del chat para la cátedra

Streamlit guarda cada turno completo con el mensaje, las preferencias, las combinaciones vistas y la respuesta. La URL contiene un identificador aleatorio en `?chat=...`. Guardala para volver al mismo chat tras cerrar la pestaña o reiniciar la aplicación. En la barra lateral, **Chats anteriores** muestra el historial compartido de esta instancia, incluidos los chats guardados antes de incorporar el panel. Cualquier visitante puede abrir y continuar una conversación. El título se toma del primer mensaje y los chats con actividad reciente aparecen primero. Para la demo, usá datos ficticios. **Nueva conversación** genera otro enlace.

La entrega dispone del clúster gratuito M0 `hilvan-memoria` en el proyecto `hilvan-modulo-6`. Para usar el clúster de la entrega desde otro equipo, solicitá al autor la URI por privado y la habilitación de la IP de salida.

La app lee **`MONGODB_URI`** del entorno o del archivo `.env` en la raíz. Con una URI configurada usa MongoDB Atlas y escribe un documento por turno en `hilvan.turnos`. Un índice único en `(chat, numero)` impide que dos pestañas sobrescriban el mismo turno. Si Atlas falla, la app informa el problema. Con la variable vacía, usa el disco local en `.hilvan/chat/`. La recuperación de fichas y la verificación del inventario siguen usando SQLite.
**Nota: dejo mi variable de entorno de MongoDB para que puedan probar con las mismas credenciales**

**Para ejecutar con Atlas**

1. Para desplegar una instancia propia, el responsable crea un clúster gratuito M0, configura un usuario de base con rol `readWrite` sobre `hilvan` y permite la IP de salida del servidor Streamlit. En una ejecución local, esa IP es la del equipo que ejecuta la app. [Configuración de Atlas](https://www.mongodb.com/docs/atlas/cli/current/atlas-cli-quickstart/)
2. Desde **Connect → Drivers**, copia la URI completa con usuario y contraseña. Para una prueba local, ejecutá `cp .env.example .env` en un clon nuevo y completá `MONGODB_URI` dentro de `.env`. Para un servidor compartido, configurá esa variable en el entorno del servidor. El archivo de ejemplo es público y `.env` está excluido de Git. [Plantilla](.env.example)
3. Iniciá Ollama y Streamlit como se indica en **Probar el flujo**. Con una instancia compartida, los profesores sólo necesitan el enlace a la aplicación. Para probar desde un clon con Atlas necesitan la URI por un canal privado y acceso de red al clúster.
4. Probá el ejemplo «Casamiento de verano», guardá la URL y cerrá la pestaña. Volvé a la app, elegí el primer mensaje en **Chats anteriores** y escribí «Mostrame otra opción». También podés abrir la URL guardada. Deben reaparecer los mensajes y el nuevo conjunto debe respetar el talle y el presupuesto. En Atlas, Data Explorer mostrará dos documentos en `hilvan.turnos` con el mismo `chat` y los números 1 y 2.

En la verificación de la entrega se usaron dos sesiones de Streamlit con Qwen y almacenamiento en disco. Al confirmar el nuevo tope se guardó la compra por $134.000. La segunda sesión recuperó los dos turnos tanto desde la URL como desde **Chats anteriores**.

En una prueba anterior con Atlas también se verificó la persistencia entre dos sesiones. Al abrir la URL guardada se recuperó el primer turno con SAC-0388. Al pedir otra opción se guardó un segundo documento con SAC-0451 y las mismas preferencias.

## Compatibilidad, explicabilidad y cobertura

La referencia semántica de un conjunto es el coseno promedio de sus fichas. El puntaje de compatibilidad suma las afinidades anotadas del saco con la ocasión y la temporada, agrega su afinidad con pantalón negro cuando corresponde y agrega el bono de la guía estacional si se compra camisa de lino (0,02 en verano). Un empate se resuelve por similitud e IDs. Los aportes describen las reglas del prototipo. [Puntaje y filtros](core/ranking.py)

Para una boda de noche en verano, en talle 50 y con $280.000 quedan **seis conjuntos**. El primer saco recuperado, SAC-0417, tiene cero unidades en 50. Entre los conjuntos viables, la similitud prefiere SAC-0388 con CAM-1150. El puntaje elige el mismo saco con CAM-1102, que sube del segundo al primer lugar. La explicación es 0,90 por ocasión + 0,90 por temporada + 0,85 por el pantalón negro + 0,02 por la camisa de lino = **2,67**. Si baja el presupuesto, el bono por lino nunca habilita una compra fuera del límite. [Comparación y aportes](reports/comparison.json)

Para una graduación en otoño, en talle 50 con camisa M, sin ropa propia y con $350.000, la similitud prefiere el saco verde SAC-0451. La compatibilidad elige el terciopelo bordó SAC-0602: 0,98 por graduación y 0,90 por otoño. En cambio, para una cena de trabajo en invierno en talle 52, ambos métodos eligen el saco de lana SAC-0187. [Comparación por situación](reports/comparison.json)

Al variar sólo el talle de saco, las cantidades de conjuntos viables para 46, 48, 50, 52, 54 y 56 son **4, 8, 6, 10, 0 y 4**. En 54 se pide aclaración. En los cinco talles con stock ambos métodos difieren en la primera combinación. Este ejercicio mide cobertura del inventario simulado. Para evaluar fairness demográfica harían falta usuarios, grupos y resultados observados. [Análisis reproducible](benchmark/analyze.py)

## Explicabilidad, cobertura por talle y drift

- **Explicabilidad local.** Para que la persona pueda entender por qué se le recomienda un conjunto, la interfaz muestra cuánto aporta cada criterio al puntaje. En el ejemplo de la boda, dos conjuntos llevaban el mismo saco. La camisa de lino sumó 0,02 puntos por la estación y llevó su conjunto de 2,65 a 2,67, suficiente para pasar del segundo al primer puesto. [Comparación de los conjuntos](reports/comparison.json)
- **Cobertura por talle.** Se cruzaron cinco ocasiones, cuatro estaciones y tres presupuestos, siempre con pantalón negro propio y camisa M. El tope bajo es el precio del conjunto más barato con stock en algún talle estudiado ($109.900 + $38.900 = $148.800). El intermedio es el presupuesto del pedido de demostración ($280.000). El alto alcanza el conjunto más caro con stock ($259.000 + $54.900 = $313.900). Los extremos se calculan antes de filtrar por ocasión. Se mantienen los seis talles pares de 46 a 56 para contar también los faltantes. Con los mismos 60 pedidos por talle, el 52 obtuvo 55 recomendaciones y el 54 ninguna. La brecha de 91,67 puntos porcentuales describe este catálogo. [Pedidos y resultados por talle](reports/coverage_drift.json)
- **Drift del presupuesto.** Se simularon 100 importes por muestra en pasos de $10.000, con semilla 42. La referencia y el control se generaron entre $150.000 y $350.000. La ventana de cambio se desplazó a $80.000–$180.000. Se midió la distancia de Kolmogorov–Smirnov y se estimó el valor p con 999 permutaciones, contando los empates con la distancia observada. Con un umbral de 0,05, el control quedó sin alerta (D = 0,13, p = 0,249) y la ventana de presupuestos menores activó la alerta (D = 0,78, p = 0,001). [Resultados del detector](reports/coverage_drift.json)

Para reproducir los experimentos de cobertura y drift, ejecutá `python -m benchmark.coverage_drift`. [Código del experimento](benchmark/coverage_drift.py)

## Evaluación y optimización del prompt

Desde el entorno activado, estas pruebas funcionan con los datos incluidos en el repositorio.

```sh
python -m unittest discover -v
python -m benchmark.validate --motor python --salida reports/evaluation.json
DEEPEVAL_TELEMETRY_OPT_OUT=YES python -m benchmark.validate --salida reports/evaluation_deepeval.json
python -m benchmark.analyze > reports/comparison.json
python -m benchmark.coverage_drift > reports/coverage_drift.json
```

Las 16 pruebas de regresión cubren cambios de stock y precio, fichas faltantes o renombradas, errores de interpretación, recuperación de una sesión de terminal y cálculo de los experimentos. [Catálogo y fuentes](benchmark/test_catalog_changes.py) · [Conversación y terminal](benchmark/test_interaction.py) · [Cobertura y drift](benchmark/test_experiments.py)

El benchmark estructurado crea un `LLMTestCase` por turno cuando se usa **DeepEval**. Evalúa tres métricas binarias con umbral 1. La variante Python ejecuta la misma rúbrica sobre los mismos casos. El evaluador contrasta la salida con las expectativas anotadas y con los archivos de fuentes originales. Un caso fallido produce un código de salida distinto de cero. [Integración DeepEval](benchmark/deep_eval.py) · [Rúbrica](benchmark/rubric.py)

| Dimensión | Qué se valida |
|---|---|
| Pertinencia | Guías correspondientes a la ocasión y la prenda propia, fichas de las categorías solicitadas, presencia entre los tres primeros de sacos anotados como pertinentes para la situación (dos para la boda de noche en verano y al menos uno en los escenarios adicionales) y ausencia de recuperación comercial cuando faltan datos o evidencia de la ocasión. |
| Fidelidad | Texto de las fuentes, prenda propia, IDs, talles, unidades, precios, total y aportes frente al JSON original. Para rechazos se comprueba la ausencia de compra y la causa esperada. |
| Acción | Recomendar, preguntar, pedir un cambio o explicar falta de evidencia. Para las aclaraciones se verifica el campo, la mención de la restricción y la pregunta concreta. El estado acumulado se contrasta con los cambios esperados. |

El grafo aprobó **22 de 22 casos y 39 de 39 turnos estructurados** con ambos motores. Cada informe registra la entrada, la expectativa, la salida, la evidencia, el pedido acumulado esperado y observado y las tres métricas por turno. [Entradas y expectativas](benchmark/cases.py) · [Resultados con DeepEval](reports/evaluation_deepeval.json) · [Resultados con Python](reports/evaluation.json)

| Caso | Resultado observado |
|---|---|
| Compra típica | Saco 50 y camisa M por $253.400. |
| Dato faltante | Pregunta talle. Al recibir 50 retoma la compra. |
| Evidencia insuficiente | Informa el alcance de las guías para la excursión y pide aclaración. |
| Presupuesto incumplido | Con talle 56 pide subir de $120.000 a $134.000. Con el nuevo tope recomienda SAC-0233. |
| Cambio de color y presupuesto | Conserva el saco verde y cambia la camisa para bajar de $243.900 a $227.900. |
| Talle de camisa ausente | Pregunta qué cambiar para la camisa XL. |
| Variante agotada | Para saco gris en 50 explica el bloqueo de stock. |
| Alternativas agotadas | Ofrece la otra camisa con el saco azul antes de pedir un cambio. |
| Otra opción | Cambia de saco conservando presupuesto, talle y pantalón propio. |
| Otra prenda propia | Con pantalón azul omite GUIA-12 y el aporte específico de pantalón negro. |

Con Ollama iniciado y el modelo descargado, este comando recorre conversaciones completas, comprueba el contexto después de cada mensaje y guarda tanto la transcripción como la evaluación.

```sh
python -m benchmark.validate_chat --salida reports/chat_evaluation.json
```

**Hallazgo conversacional.** En una evaluación previa, al escribir «Subo mi presupuesto a 134000 pesos», el extractor borró el importe y volvió a preguntarlo. Ahora una actualización inequívoca en pesos modifica únicamente el tope. En el segundo turno del caso de talle 56, el asistente conservó el pantalón negro, consultó otra vez el stock y recomendó SAC-0233 por $134.000. En el caso de la cena, «no llevo ropa propia» quedó registrado como una respuesta completa y la compra costó $150.900. En la primera conversación, el asistente mantuvo el pedido de saco y camisa al buscar otra opción. Preguntó antes de superar el presupuesto y explicó cuándo se agotaron las alternativas. Pasaron **21 de 21 turnos en once conversaciones** con Qwen en Ollama. [Entradas conversacionales](benchmark/validate_chat.py) · [Transcripción y métricas](reports/chat_evaluation.json)

**Optimización genética del prompt.** El objetivo es reconocer cuándo excluir conjuntos ya vistos. Se evalúa el prompt con Qwen2.5 3B Instruct. Cada gen activa una instrucción breve. En tres generaciones, con semilla 42, se cruzan candidatos en la frontera de Pareto y se muta un gen. Se maximizan por separado aciertos en alternativas y en otros mensajes, y se minimiza longitud. La selección prioriza el peor de los dos conteos, luego el total y finalmente la brevedad. El conjunto de reserva se evalúa después de seleccionar. Es una variante genética multiobjetivo inspirada en GEPA, con mutaciones discretas en lugar de reflexión por LLM. [Optimizador](benchmark/optimize.py) · [Artículo de GEPA](https://arxiv.org/abs/2507.19457)

En la calibración con llama.cpp se evaluaron **10 prompts distintos** sobre ocho mensajes de desarrollo. El inicial acertó 5/8 y el seleccionado 8/8. En cuatro mensajes de reserva pasaron de 3/4 a 4/4. «Quiero ver el siguiente» cambió al diagnóstico correcto de alternativa. El chat carga el prompt seleccionado del artefacto que también registra generaciones, candidatos, modelo, backend, hash de pesos y predicciones de reserva. El conjunto es pequeño y los resultados dependen del modelo. [Prompt y observaciones](prompts/selected.json)

La repetición con Ollama probó ocho candidatos y seleccionó el mismo prompt. El ganador acertó los ocho ejemplos de desarrollo y los cuatro de reserva. Para repetirla y guardar la nueva calibración por separado, ejecutá `python -m benchmark.optimize --salida reports/prompt_ollama.json`. [Calibración con Ollama](reports/prompt_ollama.json)

La calibración entregada se ejecutó en CPU con llama.cpp b9660 y los pesos GGUF locales de Qwen2.5. Como alternativa a Ollama, con `llama-cpp-python` instalado, la CLI, el optimizador y la evaluación conversacional admiten `--gguf RUTA_AL_MODELO`. Este modo usa ChatML y salida restringida. Distintas versiones del motor pueden alterar las extracciones. [Backend en proceso](core/local_model.py) · [Referencia de llama-cpp-python](https://llama-cpp-python.readthedocs.io/en/latest/api-reference/)
