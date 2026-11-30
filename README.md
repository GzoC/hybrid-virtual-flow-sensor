# Sensor virtual híbrido de caudal

Banco de pruebas de una bomba centrífuga de agua con variador. A partir de rpm reales, marcha y dos presiones, estima el **caudal total de la bomba**. Cada fila conserva la estimación física, la de ML directo, la híbrida, las bandas disponibles y el motivo de cualquier abstención. Funciona con archivos locales, sin credenciales, GPU ni equipos industriales.

## Reproducir la demo

Desde una terminal con Git y uv instalado, ejecutar lo siguiente. La primera instalación descarga Python y los paquetes bloqueados. El panel resultante funciona también desconectado.

```sh
git clone https://github.com/GzoC/hybrid-virtual-flow-sensor.git
cd hybrid-virtual-flow-sensor
uv sync --locked
uv run --locked flow demo --seed 3701 --out runs/demo
```

Abrir **`runs/demo/evaluation/report.html`** en el navegador. Seleccionar una corrida, inspeccionar la gráfica o mover el selector de muestra. El selector de período permite pasar de la prueba final al cambio de régimen. Las descargas contienen todo el archivo de evaluación, incluidos ambos períodos. Hay una copia generada del [panel](evidence/demo/report.html), de las [predicciones](evidence/demo/predictions.csv) y de las [métricas y metadatos](evidence/demo/metrics.json). Para usar la copia de GitHub, descargar el HTML y abrirlo localmente.

## Resultado obtenido

Prueba sintética de 560 observaciones posteriores al ajuste y a la calibración. MAE, RMSE, sesgo y ancho medio en m³/h. La cobertura usa las observaciones emitidas con banda y referencia.

| Enfoque | Emitidas | MAE | RMSE | Sesgo | Cobertura | Ancho |
|---|---:|---:|---:|---:|---:|---:|
| Física | 454/560 (81,1 %) | 2,72 | 3,03 | −2,72 | 96,9 % | 8,39 |
| ML directo | 427/560 (76,3 %) | 3,07 | 3,86 | −0,77 | 94,8 % | 12,75 |
| Híbrido | 427/560 (76,3 %) | 0,59 | 0,78 | +0,01 | 91,3 % | 2,79 |

En las **427 filas comunes**, los MAE fueron **2,69 / 3,07 / 0,59** en el mismo orden. En las **150 filas comunes del cambio de régimen**, fueron **0,67 / 2,81 / 2,29**. La curva física pasó a ser la mejor y el intervalo híbrido cubrió el 29,3 % frente al 90 % nominal. El [análisis](docs/EVALUACION.md) explica las abstenciones y los denominadores.

## Comandos independientes

La demo guarda las configuraciones efectivas y el artefacto entrenado. Estos comandos reproducen cada etapa con la misma configuración.

```sh
uv run --locked flow simulate --seed 3701 --out runs/steps/series.csv
uv run --locked flow validate-data --csv runs/steps/series.csv --labelled
uv run --locked flow train --csv runs/steps/series.csv --training runs/demo/training.json --out runs/steps/model.joblib
uv run --locked flow evaluate --csv runs/steps/series.csv --model runs/steps/model.joblib --origin synthetic --out runs/steps/evaluation
uv run --locked flow predict --csv examples/ot-predict.csv --mapping examples/ot-mapping.json --model runs/steps/model.joblib --out runs/steps/ot.csv
```

## Usar otro CSV

1. Copiar el [mapeo de ejemplo](examples/ot-mapping.json). Declarar nombres, unidades, referencia de presión, banderas y antigüedad disponibles. El [contrato](docs/DATOS.md) explica cómo alinear las señales y definir corridas.
2. Verificar la disposición hidráulica y adaptar el [proceso](src/flow_sensor/defaults/process.json), incluida la hipótesis de circuito aislado al detenerse. La [formulación](docs/HIDRAULICA.md) describe la procedencia y el rango de cada parámetro.
3. Para un histórico nuevo, usar el entrenamiento por defecto, que reserva prueba cronológica y deja la fracción de cambio de régimen en cero. Proporcionar un caudalímetro de referencia para entrenar y evaluar. Un CSV corto permite probar inferencia con el modelo de la demo.

```sh
uv run --locked flow validate-data --csv examples/valid.csv --mapping examples/ot-mapping.json --labelled
uv run --locked flow evaluate --future --csv examples/valid.csv --mapping examples/ot-mapping.json --model runs/demo/model.joblib --out runs/ot-evaluation
uv run --locked flow predict --csv examples/ot-predict.csv --mapping examples/ot-mapping.json --model runs/demo/model.joblib --out runs/ot-estimates.csv
```

El ejemplo OT es un **archivo ilustrativo construido a mano**. La evaluación externa usa el rótulo «Datos aportados por el usuario» para indicar la ruta de ingreso. Al evaluar un archivo sintético usar `--origin synthetic`. En un proyecto propio, sustituir las rutas de los ejemplos y pasar `--mapping` y `--process` al comando `train`. Abrir el `report.html` generado en el destino de esa evaluación.

Los artefactos `.joblib` usan pickle. Cargar exclusivamente modelos propios de procedencia confiable. El panel abre informes precalculados. Para una revisión de portafolio bastan el HTML, el CSV y el JSON.

## Verificación y piloto

```sh
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest -q
```

El [guion de cinco minutos](docs/DEMO.md) recorre una estimación, un dato caducado y la pérdida de cobertura. El [registro de verificación](docs/VERIFICACION.md) distingue pruebas numéricas, navegador y CI. El alcance actual es monitoreo en un banco ficticio. Para pasar a planta hacen falta un piloto en paralelo con instrumento calibrado y los datos indicados en [límites y piloto](docs/PILOTO.md).
