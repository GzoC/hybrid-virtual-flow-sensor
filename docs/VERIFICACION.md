# Verificación del banco de caudal

Se partió de `5f07f9b` con Python 3.14.5, uv 0.11.19 y el entorno Windows bloqueado. Antes de cambiar el supervisor, una lectura independiente del CSV publicado reprodujo el diagnóstico original para la salida operativa. En prueba final hubo 454 emisiones, MAE 0,738659 y cobertura 91,8502 %. Bajo cambio de régimen hubo 226, MAE 1,781298 y cobertura 53,0973 %. Los resultados nuevos se encuentran en la [comparación por período](EVALUACION.md).

| Hallazgo | Causa y corrección | Regresión ejecutada |
|---|---|---|
| Identidad histórica | El filtro de fechas admitía sustituciones. La CLI verifica el SHA-256 y el mapeo del histórico completo antes de emitir un informe. | Reproducción legítima, fila aislada, referencia modificada, corrida sustituida, mapeo alterado y artefacto sin huella. Para futuro se probaron el último instante y un microsegundo a cada lado. |
| Sobrescritura | Se abría la salida sin cotejar las rutas. Todos los comandos que escriben comparan destinos, entradas y alias antes de la primera escritura. | Predict, simulate, train, evaluate y demo. Se verificaron rutas equivalentes, un enlace duro y conservación de bytes. Regenerar la evaluación en el mismo destino produce los mismos resultados. |
| Cadencia | El intervalo entre campañas se interpretaba como hueco interno. Cada corrida reinicia su cadencia y conserva las comprobaciones cronológicas globales. | B aislada y A+B devuelven filas idénticas para B. Un hueco dentro de B invalida la muestra y exige recuperar estabilidad. |
| Estabilidad | Los incrementos pequeños consecutivos podían ocultar una rampa. Se comprueba la amplitud de rpm y altura en una ventana pasada completa. | Rampas ascendentes y descendentes, recuperación en meseta con ruido, causalidad por prefijos y pruebas existentes de parada y pérdida de señal. |
| Salida operativa | Las métricas omitían el valor escogido durante el respaldo. El informe puntúa la estimación y los límites de su fuente. | Un cálculo separado con csv y statistics reconstruye errores, cobertura, ancho, abstenciones y conteos desde el CSV. En Edge se inspeccionaron filas híbrida, física, detenida e inválida. |
| Reproducibilidad | Los hashes exactos dependen del cálculo en punto flotante. Se distinguen identidad local y equivalencia entre plataformas. | El comparador de CI recorre todas las filas y métricas, exige categorías y conteos exactos y contrasta flotantes con tolerancia explícita. |

## Ejecución

Las **60 pruebas** pasaron en Windows local. La ejecución de GitHub Actions del commit `2a93988` aprobó en Windows y Ubuntu la instalación bloqueada, Ruff, formato, suite, demo, inferencia OT y equivalencia de las 840 filas evaluadas con la referencia Windows. [Resultados de ambos sistemas](https://github.com/GzoC/hybrid-virtual-flow-sensor/actions/runs/46419599203)

Se ejecutaron `uv sync --locked`, Ruff, formato, pytest y `flow demo --seed 3701`. La cadena independiente usó `simulate`, `validate-data`, `train`, `evaluate` y `predict`. También se ejecutó `evaluate --future` con el mapeo OT. El CSV de seis filas sin caudalímetro emitió 67,50 m³/h a las 13:00:15 UTC y se abstuvo en la muestra caducada siguiente. La demo mantuvo veinte corridas y 2.800 observaciones.

El ensayo del navegador usó Edge/Chromium 158.0.4370.45 en Windows, con un perfil temporal. Cambió períodos y corridas, leyó el valor y la procedencia de cuatro muestras, accionó ambos enlaces de descarga y comparó sus archivos byte por byte. Para repetirlo con Playwright como herramienta opcional, ejecutar lo siguiente y sustituir la ruta del navegador si corresponde.

```powershell
uv run --no-project --python 3.13 --with playwright scripts/verify_browser.py runs/demo/evaluation --executable "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
```

![Panel con serie temporal, muestra seleccionada y salida operativa](../evidence/demo/panel.jpg)

## Repetición exacta en Windows

La demo y las etapas independientes con iguales versiones y semilla generaron archivos idénticos en esta máquina. Los bytes descargados desde Edge también coincidieron con los archivos CSV y JSON. Estos hashes identifican las copias publicadas en [evidence/demo](../evidence/demo).

| Archivo | SHA-256 |
|---|---|
| predictions.csv | 0c32e91687b466bb4b3e1b5b6100ab16c83c80b241982a82b4bdb330f404c5d8 |
| metrics.json | 4a83d5161f844201af2e07f1d4238dab9be160fe492d8c69cb3094e5c7badd71 |
| report.html | 26692a245d006b94aa780820701df1701a67a0db2c21826daa4a1061c1be1114 |

## Equivalencia entre plataformas

En el [flujo de CI](https://github.com/GzoC/hybrid-virtual-flow-sensor/actions/workflows/ci.yml), Windows y Ubuntu ejecutan `uv run --locked python scripts/compare_evidence.py runs/ci/evaluation`. El criterio exige igualdad del SHA-256 del CSV simulado, orden y número de filas, instantes, corridas, campos vacíos, motivos, estados, procedencias y conteos. Para señales, estimaciones, límites y métricas se exige |a − b| ≤ max(1e−8, 1e−9 × max(|a|, |b|)). Se conserva la precisión original en el artefacto y la exportación.

`fit_digest` resume las señales, la predicción física y las etiquetas usadas en el ajuste. `model_id` toma 16 dígitos hexadecimales del SHA-256 de los metadatos del ajuste y la calibración, incluidos configuración, versión del esquema, versiones numéricas, cortes, límites, validación y `fit_digest`. En la evidencia Windows es `d3f277e29e9352c2`. Otra plataforma puede producir un ID distinto ante diferencias en el último bit. Cada fila debe apuntar al ID de su propio informe. El SHA-256 del archivo de entrada y el mapeo se registran por separado.
