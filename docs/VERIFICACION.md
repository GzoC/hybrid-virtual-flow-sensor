# Evidencia reproducible

La ejecución de referencia usó Windows, CPython 3.14.5, uv 0.11.19 y la semilla 3701. Se instaló con `uv sync --locked`. El archivo `uv.lock` conserva versiones y hashes de distribuciones. `metrics.json` incluye versiones de ejecución, configuración, cortes, semilla, huella del CSV y calibración. El modelo joblib se vuelve a generar localmente con la demo.

| Comprobación | Resultado observado |
|---|---|
| Ruff y formato | `ruff check .` y `ruff format --check .` correctos |
| pytest | 40 pruebas aprobadas |
| Demo completa | 2.800 filas simuladas, 560 de prueba final, 280 de cambio de régimen |
| Inferencia OT | CSV de seis filas sin caudalímetro. En la cuarta fila se emite el híbrido y en la quinta se rechaza el dato caducado. |
| Contrato | Ejemplo válido admitido. Ejemplo sin zona horaria rechazado con campo y línea. |
| Archivos del panel | Una segunda evaluación del mismo artefacto reproduce CSV, JSON y HTML. La suite contrasta los bytes ofrecidos por ambos enlaces y los números de la serie con los archivos exportados. |
| HTTP y navegador | Respuesta 200 en loopback. Inspección visual de la gráfica y su banda. Se alternó a cambio de régimen, se seleccionaron filas comunes y se abrió el desglose. La tabla mostró 150 filas comunes y 29,3 % de cobertura híbrida. |

Los ensayos cubren cálculo manual de presión y caudal, cambios de unidad y velocidad de referencia, monotonía e inversión inválida, arranques y parada con/sin aislamiento, datos viejos, duplicados y huecos, exclusión de columnas, separación por corridas y causalidad por prefijos. Cambiar los objetivos y presiones de prueba deja idénticos el ajuste y los intervalos. Otra prueba reconstruye el cuantil desde las filas de calibración y comprueba la salida sin banda cuando faltan muestras.

La carpeta [evidence/demo](../evidence/demo) contiene sólo resultados sintéticos de esta ejecución. No se conectó una bomba ni se registraron datos de planta. El flujo de [GitHub Actions](https://github.com/GzoC/hybrid-virtual-flow-sensor/actions/workflows/ci.yml) ejecuta la instalación, Ruff, formato, pruebas, demo e inferencia sin etiqueta en Windows y Ubuntu.
