# Guion de cinco minutos

| Tiempo | Qué mostrar | Qué comprobar |
|---|---|---|
| 0:00–0:45 | Desde el clon ejecutar `uv sync --locked` y `uv run --locked flow demo --seed 3701 --out runs/demo`. Para la presentación, instalar antes las dependencias. | El informe abre sin credenciales en `runs/demo/evaluation/report.html`. El encabezado indica «Datos sintéticos». |
| 0:45–1:40 | En Prueba final seleccionar R15 y mover el cursor por la curva. | A las 02:44:15 UTC el híbrido estima 40,90 m³/h frente a 40,86 de referencia. La banda va de 39,47 a 42,33. |
| 1:40–2:35 | Abrir el desglose de métricas. Cambiar de todas las filas a comunes con referencia. | 427 predicciones híbridas sobre 560 filas. La comparación común conserva esas mismas 427 para todos los modelos. |
| 2:35–3:25 | Seleccionar Cambio de régimen. Revisar los estados y la cobertura. | 76 respaldos físicos. El MAE común del modelo físico baja a 0,67 m³/h. La cobertura híbrida cae al 29,3 %. |
| 3:25–4:25 | Ejecutar la inferencia independiente de abajo y abrir el CSV. | A las 13:00:15 UTC, 67,51 m³/h híbridos. Cinco segundos después `age_s=24` supera el máximo de 8 y la estimación queda vacía. |
| 4:25–5:00 | Usar las descargas CSV y JSON del informe. Mostrar el identificador en la fila y los cortes en el JSON. | Se puede seguir cada predicción a su configuración e identificar qué se tendría que medir en un piloto. |

```sh
uv run --locked flow predict --csv examples/ot-predict.csv --mapping examples/ot-mapping.json --model runs/demo/model.joblib --out runs/ot-estimates.csv
uv run --locked flow validate-data --csv examples/invalid.csv --mapping examples/ot-mapping.json
```

El último comando termina con código 2 e identifica el archivo, la línea 2 y el campo timestamp que carece de zona horaria.
