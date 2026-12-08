# Probador Hilván

Trabajo práctico de Aplicaciones con agentes, LLMs y RAG · Módulo 6

**Integrante único:** Luka Benjamin Malegni.

Asistente conversacional en español para quien busca un saco y, opcionalmente, una camisa para un casamiento de noche en verano. Combina ropa propia con prendas del catálogo de demostración. Informa cuánto costaría la compra en pesos argentinos y qué guía, ficha y fila de inventario respaldan la elección. Si falta información o el conjunto excede el presupuesto, termina el turno con una pregunta.

## Estructura

```text
app.py                  Interfaz Streamlit
core/                   Paquete de la aplicación
  assistant.py          Grafo LangGraph y CLI
  data.py               Catálogo SQLite/FTS5 y validación de preferencias
  interpreter.py        Extracción estructurada con Ollama
  local_model.py        Backend opcional llama.cpp
  memory.py             Persistencia clave-valor con dbm
  ranking.py            Restricciones, compatibilidad y ordenamientos
  retrieval.py          Recuperación de guías y fichas
data/                   Corpus e inventario de demostración
prompts/                Prompts base, alternativas y prompt optimizado
benchmark/              Validación, análisis y optimización
reports/                Salidas de evaluación versionadas
```

Los nombres de módulos, funciones y clases están en inglés. Las claves del dominio, los prompts y las salidas de evaluación se mantienen en español para conservar el contrato de datos y los artefactos existentes.

## Probar el flujo

Desde la raíz del proyecto, con Python 3.12 o 3.14 y SQLite con FTS5. La instalación limpia requiere acceso a PyPI. En la copia de trabajo se verificaron Python 3.14.10, LangGraph 0.2.74 y Streamlit 1.56.0. Las dependencias directas están en [requirements.txt](requirements.txt).

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m core.assistant --demo
```

La demo usa entradas estructuradas y funciona sin descargar un modelo. Para el chat libre, **Ollama** debe servir `qwen2.5:3b` en `127.0.0.1:11434`. Iniciá `ollama serve` si hace falta. Desde otra terminal, con el entorno activado, ejecutá lo siguiente.

```sh
ollama pull qwen2.5:3b
streamlit run app.py --server.address 127.0.0.1
```

Abrí [el probador](http://127.0.0.1:8501). También podés conversar en terminal con `python -m core.assistant --modelo qwen2.5:3b --sesion prueba`. Por CLI se ingresa un mensaje por línea. El modelo se ejecuta en la máquina local y no requiere clave de API.

| Prueba | Qué ingresar | Qué observar |
|---|---|---|
| Compra viable | «Tengo un casamiento de noche en verano. Tengo un pantalón negro, uso saco 50 y camisa M. Puedo gastar hasta 280000 pesos.» | Saco SAC-0388, camisa CAM-1102 y total de $253.400. El pantalón propio queda fuera de la suma. |
| Continuación | «Mostrame otra opción». Luego «Prefiero verde oscuro y ahora tengo hasta 230000 pesos». | Conserva talle, ocasión y prendas propias. Para el nuevo tope, el conjunto verde cuesta $227.900. |
| Presupuesto imposible | En una conversación nueva, «Voy a una boda de noche en verano con mi pantalón negro. Busco solo saco en talle 56 por hasta 120000 pesos». | Explica que el mínimo es $134.000 y pregunta si se acepta. |
| Cobertura insuficiente | Cambiar el evento a una excursión de montaña. | Explica la cobertura de las guías y pregunta si sirve cambiar la ocasión. |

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
2. **Recuperar.** Comprueba la cobertura de la ocasión y busca las guías aplicables por tema e identificador en FTS5. Busca fichas de saco y, cuando se pide, de camisa. Ordena por similitud con el pedido y guarda textos e identificadores en el estado. La ausencia de una guía necesaria o de fichas dispara una aclaración.
3. **Verificar.** Consulta cada ID recuperado y el talle solicitado en las tablas SQLite `producto` y `stock`. Un saco requiere afinidad de ocasión y temporada de al menos 0,5, además del color solicitado. Para cada variante comprueba unidades positivas. Forma el producto cartesiano de sacos y camisas elegibles y compara la suma de precios con el presupuesto. Cuando el precio es el bloqueo informa el mínimo para el pedido completo. También distingue un talle ausente de uno agotado.
4. **Ordenar.** Calcula dos órdenes sobre exactamente las mismas combinaciones elegibles. En pedidos de alternativa excluye los conjuntos vistos y prioriza cambiar de saco. Si sólo quedan variantes con el mismo saco, las ofrece antes de preguntar si se acepta cambiar alguna condición.
5. **Presentar.** Devuelve por separado la prenda propia y los productos a comprar, con ID, talle, precio, stock, total, guías, fichas y aportes al puntaje. El texto comercial se construye con los valores verificados. Sólo registra el conjunto como visto después de una recomendación. Una aclaración conserva el contexto para el turno siguiente. Si el usuario responde «sí» al único mínimo propuesto, se aplica ese importe y se vuelve a verificar la compra.

LangGraph implementa el grafo compilado, el estado tipado y las ramas. LangChain Core aporta la configuración de ejecución que entrega el modelo y la conexión a las herramientas. La API local de Ollama ya admite un esquema JSON, por lo que se llama directamente desde Python. El alcance y las herramientas son conocidos de antemano y se resuelven con un solo grafo. [Implementación](core/assistant.py) · [Referencia de StateGraph](https://reference.langchain.com/python/langgraph/graph/state/StateGraph)

## Corpus, recuperación y almacenamiento

El catálogo **simulado** proviene del prototipo de vestuario del proyecto. Contiene ocho fichas de saco, dos de camisa, tres guías editoriales, precios enteros en ARS, existencias por talle y afinidades anotadas. Los identificadores permiten volver a la fuente. Cada guía o ficha es un fragmento completo. La guía GUIA-07 trata la ocasión, GUIA-03 los materiales de verano y GUIA-12 la combinación con pantalón negro. Sólo se cita esta última cuando el usuario declara esa prenda. [Datos originales](data/catalog.json)

La estrategia adapta las diapositivas de **Módulo 6, clase 2, Bases NoSQL y RAG**, en particular los fragmentos identificables, el filtrado por metadatos, la similitud vectorial, el reordenamiento y la memoria clave-valor. FTS5 filtra por categoría. El buscador representa consulta y ficha con palabras normalizadas de peso 1 y conceptos de peso 2, como frescura, formalidad y tonos oscuros. Por ejemplo, «verano» y «tropical» activan el concepto de frescura. Ordena por coseno. El vocabulario de dominio es explícito y no requiere un modelo de embeddings descargable. El corpus es lo bastante pequeño para conservar todas las fichas de la categoría. Truncar antes del chequeo de stock podría descartar la única compra viable. El campo histórico `sem` del prototipo no interviene en la comparación. [Recuperador](core/retrieval.py)

SQLite crea las tablas e índices FTS5 en memoria y los carga desde el JSON al abrir el catálogo. La producción de la respuesta siempre consulta los datos estructurados del turno. Es una foto de inventario académico, sin reservas ni sincronización con un comercio. [Carga y esquema](core/data.py)

La CLI implementa **persistencia NoSQL** con `dbm.dumb`, un almacén clave-valor de la biblioteca estándar. `--sesion ana` lee y escribe un documento JSON bajo la clave `ana` en `.hilvan/`. Guarda preferencias, combinaciones vistas y aclaración pendiente, incluido el mínimo ofrecido. Un bloqueo de archivo serializa la lectura, el turno y la escritura entre procesos en Linux. En Streamlit cada pestaña mantiene su propia sesión en memoria. [Almacén de sesiones](core/memory.py)

Para comprobar la persistencia con dos procesos distintos, ejecutá estos dos comandos en orden.

```sh
echo '{"evento":"boda de noche","estacion":"verano","propias":"pantalón negro","talle":50,"presupuesto":280000,"camisa":"M"}' | python -m core.assistant --campos --sesion ana
echo '{"alternativa":true}' | python -m core.assistant --campos --sesion ana
```

Con una clave nueva, los sacos observados son SAC-0388 y SAC-0451. Otra clave empieza preguntando el evento.

## Compatibilidad, explicabilidad y cobertura

La referencia semántica de un conjunto es el coseno promedio de sus fichas. El puntaje de compatibilidad suma las afinidades anotadas del saco con la ocasión y la temporada, agrega su afinidad con pantalón negro cuando corresponde y agrega 0,02 si se compra camisa de lino. Un empate se resuelve por similitud e IDs. Los aportes describen las reglas del prototipo. [Puntaje y filtros](core/ranking.py)

En talle 50 y con $280.000 quedan **seis conjuntos**. El primer saco recuperado, SAC-0417, tiene cero unidades en 50. Entre los conjuntos viables, la similitud prefiere SAC-0388 con CAM-1150. El puntaje elige el mismo saco con CAM-1102, que sube del segundo al primer lugar. La explicación es 0,90 por ocasión + 0,90 por temporada + 0,85 por el pantalón negro + 0,02 por la camisa de lino = **2,67**. Si baja el presupuesto, el bono por lino nunca habilita una compra fuera del límite. [Comparación y aportes](reports/comparison.json)

Al variar sólo el talle de saco, las cantidades de conjuntos viables para 46, 48, 50, 52, 54 y 56 son **4, 8, 6, 10, 0 y 4**. En 54 se pide aclaración. En los cinco talles con stock ambos métodos difieren en la primera combinación. Este ejercicio mide cobertura del inventario simulado. Para evaluar fairness demográfica harían falta usuarios, grupos y resultados observados. [Análisis reproducible](benchmark/analyze.py)

## Evaluación y optimización del prompt

```sh
DEEPEVAL_TELEMETRY_OPT_OUT=YES python -m benchmark.validate --salida reports/evaluation_deepeval.json
python -m benchmark.validate --motor python --salida reports/evaluation.json
python -m benchmark.analyze
python -m benchmark.validate_chat
python -m benchmark.optimize --salida prompts/selected.json
```

El primer comando crea un `LLMTestCase` por turno y aplica tres métricas nativas personalizadas de **DeepEval**, con umbral 1. La variante Python ejecuta las mismas funciones. La rúbrica es determinista y usa el catálogo como oráculo independiente. Los últimos dos comandos usan Ollama con Qwen. La salida del benchmark es distinta de cero si falla un caso. [Integración DeepEval](benchmark/deep_eval.py) · [Documentación de métricas personalizadas](https://deepeval.com/docs/metrics-custom)

| Dimensión | Qué se valida |
|---|---|
| Pertinencia | Guías correspondientes a la ocasión y la prenda propia, fichas de las categorías solicitadas, al menos dos sacos con relevancia anotada entre los tres primeros y ausencia de recuperación comercial cuando faltan datos o evidencia de la ocasión. |
| Fidelidad | Texto de las fuentes, prenda propia, IDs, talles, unidades, precios, total y aportes frente al JSON original. Para rechazos se comprueba la ausencia de compra y la causa esperada. |
| Acción | Recomendar, preguntar, pedir un cambio o explicar falta de evidencia. Para las aclaraciones se verifica el campo, la mención de la restricción y la pregunta concreta. El estado acumulado se contrasta con los cambios esperados. |

El grafo aprobó **10 de 10 casos y 17 de 17 turnos estructurados** con ambos motores. Cada informe registra la entrada, la expectativa, la salida, la evidencia y las tres métricas por turno. El comando de DeepEval desactiva la telemetría para ejecutar la rúbrica localmente. [Entradas y expectativas](benchmark/cases.py) · [Rúbrica](benchmark/rubric.py) · [Resultados con DeepEval](reports/evaluation_deepeval.json) · [Resultados con Python](reports/evaluation.json)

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

La primera evaluación del chat encontró un error de memoria. Después de elegir el conjunto verde de $227.900, «¿Tenés otra alternativa?» hizo que el extractor cancelara la camisa y ofreciera sólo SAC-0451 por $189.000. El flujo ahora conserva el pedido completo cuando el clasificador detecta una alternativa y el mensaje contiene únicamente palabras para navegar entre opciones. Un mensaje que también nombra un color, un importe o un talle sigue pasando por el extractor. La repetición con Qwen y el flujo corregido aprobó **10 de 10 turnos en cinco conversaciones**. En ese turno conservó la camisa y preguntó qué preferencia aceptaría cambiar el usuario. [Benchmark conversacional](benchmark/validate_chat.py) · [Salidas del chat con Qwen](reports/chat_evaluation.json)

**Optimización genética del prompt.** El objetivo es reconocer cuándo excluir conjuntos ya vistos. Se evalúa el prompt con Qwen2.5 3B Instruct. Cada gen activa una instrucción breve. En tres generaciones, con semilla 42, se cruzan candidatos en la frontera de Pareto y se muta un gen. Se maximizan por separado aciertos en alternativas y en otros mensajes, y se minimiza longitud. La selección prioriza el peor de los dos conteos, luego el total y finalmente la brevedad. El conjunto de reserva se evalúa después de seleccionar. Es una variante genética multiobjetivo inspirada en GEPA, con mutaciones discretas en lugar de reflexión por LLM. [Optimizador](benchmark/optimize.py) · [Artículo de GEPA](https://arxiv.org/abs/2507.19457)

Se evaluaron **10 prompts distintos** sobre ocho mensajes de desarrollo. El inicial acertó 5/8 y el seleccionado 8/8. En cuatro mensajes de reserva pasaron de 3/4 a 4/4. «Quiero ver el siguiente» cambió al diagnóstico correcto de alternativa. El chat carga el prompt seleccionado del artefacto que también registra generaciones, candidatos, modelo, backend, hash de pesos y predicciones de reserva. El conjunto es pequeño y los resultados dependen del modelo. [Prompt y observaciones](prompts/selected.json)

La calibración entregada se ejecutó en CPU con llama.cpp b9660 y los pesos GGUF locales de Qwen2.5. Como alternativa a Ollama, con `llama-cpp-python` instalado, la CLI, el optimizador y la evaluación conversacional admiten `--gguf RUTA_AL_MODELO`. Este modo usa ChatML y salida restringida. Distintas versiones del motor pueden alterar las extracciones. [Backend en proceso](core/local_model.py) · [Referencia de llama-cpp-python](https://llama-cpp-python.readthedocs.io/en/latest/api-reference/)
