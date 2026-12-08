# TP grupal · Módulo 6

La entrega de vestuario está en [Probador Hilván](vestuario/README.md). La interfaz para la cátedra se ejecuta con Streamlit y usa Ollama localmente.

## Tema 1 · Asistente para preparar una consulta médica

Base ejecutable del TP grupal del Módulo 6. La persona declara el motivo de consulta y cuántas veces faltó a controles anteriores. Para la revisión profesional, la aplicación reúne esos datos, una predicción de inasistencia al próximo control de hipertensión y antecedentes del paciente con identificador y fecha. La condición y el objetivo predictivo son propuestas iniciales para discutir en el grupo.

## Probar desde la carpeta del proyecto

Se probó con Python 3.14.10. La versión inicial usa la biblioteca estándar y se ejecuta en la terminal, sin claves ni servicios externos.

```bash
python3 asistente.py --paciente P01 --motivo "Control de presión" --ausencias 2
python3 asistente.py --paciente P01 --motivo "Control de presión"
python3 asistente.py --paciente P01 --motivo "Cefalea" --ausencias 0
python3 validar.py
```

El primer comando devuelve la nota N01 y una predicción positiva. El segundo pide las ausencias faltantes. El tercero conserva lo declarado y la predicción e indica que no encontró antecedentes pertinentes.

## Datos y funcionamiento

Todos los registros se crearon a mano para este ejercicio. En datos/controles.csv, cada fila corresponde a un paciente distinto. La variable disponible antes del turno es el número de ausencias anteriores. La etiqueta no_asistio vale 1 si la persona faltó al siguiente control. Ocho filas sirven para aprender un umbral y cuatro pacientes diferentes se reservan para evaluación. El modelo se inicializa en memoria al ejecutar la predicción.

El corpus datos/notas.json contiene tres notas de dos pacientes ficticios. En cada consulta se seleccionan las notas del paciente, se normalizan mayúsculas y tildes, se descartan palabras frecuentes y se ordenan las notas por la cantidad de términos compartidos. Se devuelven hasta dos coincidencias con su texto original. El tamaño del corpus permite hacerlo en memoria, sin construir un índice externo. Una pregunta con sinónimos puede quedar sin evidencia.

```mermaid
flowchart TD
    A[Formulario en terminal] --> B{Datos completos y válidos}
    B -->|No| C[Pedir dato o corrección]
    B -->|Sí| D[Predecir inasistencia]
    D --> E[Buscar notas del paciente]
    E --> F[Resumen con notas citadas o aviso de evidencia insuficiente]
```

## Evaluación y trabajo pendiente

El archivo evaluacion.json contiene entradas, resultados esperados, salidas observadas y veredictos de cinco casos. Para regenerarlo, ejecutar `python3 validar.py > evaluacion.json`. El caso de aislamiento usa el mismo motivo que el caso típico y devuelve únicamente N03 para P02. El umbral aprendido fue de dos ausencias. El clasificador acertó tres de cuatro casos reservados y dio un falso positivo para S11. La muestra sintética sirve para verificar el circuito y no permite estimar desempeño real.

Para completar el TP falta integrar un agente con LLM que decida cuándo pedir datos, invocar el clasificador y consultar antecedentes, y genere un resumen revisable con citas. Las funciones de asistente.py y los casos actuales son la base para esa integración. El equipo deberá documentar el modelo y las dependencias elegidas, repetir el benchmark sobre las respuestas del agente, revisar su fidelidad a las notas y cerrar el informe con esos resultados.
