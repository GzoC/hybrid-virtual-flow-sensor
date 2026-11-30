# Evaluación y dominio de aplicación

La demo de semilla 3701 tiene veinte corridas completas de 140 registros. R01–R10 se usan para entrenar, R11–R14 para calibrar, R15–R18 para prueba final y R19–R20 para el cambio de régimen. El cambio está fijado en el generador. Las particiones y sus extremos UTC constan en el JSON del modelo. Cada corrida tiene sus propios niveles operativos, resistencia y sesgo. En históricos propios, agrupar las repeticiones de una campaña antes de hacer los cortes.

El supervisor causal reinicia la historia al cambiar de corrida y después de una señal inválida, excepto por la copia duplicada que descarta. Requiere 15 segundos de estabilidad al iniciar, tras una conmutación de marcha, un salto mayor a 100 rpm o a 3,5 m de altura entre muestras consecutivas válidas. El primer registro en marcha tras un corte comienza con historia vacía. Los límites físicos y la parada comprobada se evalúan antes de publicar. No hay suavizado centrado, interpolación, rezagos aprendidos ni ventanas que crucen particiones.

Los dos modelos de boosting de árboles reciben idénticas variables (rpm, presión de succión, presión de descarga y altura diferencial). Marcha interviene en el supervisor común. Se usan 60 árboles y tasa 0,08. Se elige profundidad 2 o 3 para cada modelo por MAE en dos validaciones progresivas internas. En la demo se ajusta con R01–R05 y se valida en R06, y luego se ajusta con R01–R09 y se valida en R10. El reajuste final usa todas las observaciones de entrenamiento admisibles. La selección no consulta los períodos posteriores. `meta.cv` guarda pliegues, puntuaciones y profundidad elegida.

La curva física se fija de antemano. El objetivo residual de una fila es Q_medido − Q_físico y la salida híbrida es Q_físico + residual_estimado. Ninguna etiqueta interviene en Q_físico. Los identificadores, tiempos absolutos, objetivos y variables ocultas se excluyen de ambas matrices de aprendizaje. La caja de mínimos y máximos ML se obtiene de filas admisibles de entrenamiento. Estar dentro de esa caja no asegura que la combinación o el régimen sean conocidos.

### Emisión e incertidumbre

Ante una entrada inválida, una transición detectada o una inversión fuera de dominio, los campos de estimación quedan vacíos. Si la física es válida y el punto sale de la caja ML, se publica exclusivamente la física con su propia banda. Si la salida de un árbol excede los límites de caudal, se retira esa salida y el motivo lo indica. Una parada aislada comprobada usa la regla de cero común a los tres métodos. Los desgloses de marcha permiten estudiar por separado la contribución de esas filas.

Para cada enfoque y estado (marcha/parada), ordenar los errores absolutos de calibración y usar el elemento de rango **ceil((n + 1) × 0,90)**, contado desde 1. La banda es la estimación ± ese radio, en m³/h. Se requiere n ≥ 20 y rango ≤ n. Si faltan muestras se declara «intervalo no disponible». En la demo hay 393 muestras de calibración en marcha para física y 392 para los modelos ML. Hay 68 detenidas para cada método. El intervalo detenido puede extenderse por debajo de cero por la simetría del método. Los límites se publican íntegros. La cobertura empírica se mide sólo donde existen banda y referencia. El nivel nominal carece de garantía bajo dependencia temporal o deriva.

### Lectura del ensayo

| Período / modelo | Filas emitidas | MAE en emitidas | MAE común | Cobertura | Ancho medio |
|---|---:|---:|---:|---:|---:|
| Final · físico | 454/560 | 2,72 | 2,69 | 96,9 % | 8,39 |
| Final · directo | 427/560 | 3,07 | 3,07 | 94,8 % | 12,75 |
| Final · híbrido | 427/560 | 0,59 | 0,59 | 91,3 % | 2,79 |
| Cambio · físico | 226/280 | 0,70 | 0,67 | 99,1 % | 8,38 |
| Cambio · directo | 150/280 | 2,81 | 2,81 | 83,3 % | 11,92 |
| Cambio · híbrido | 150/280 | 2,29 | 2,29 | 29,3 % | 2,76 |

El híbrido corrige una subestimación sistemática de la curva nominal en la prueba final. En el bloque de cambio, la curva del simulador pierde altura y aparece una deriva de presión superior. Allí la física ya tiene sesgo medio cercano a cero y añadir la corrección aprendida deja un sesgo híbrido de +2,12 m³/h. El bloque combina cambios simultáneos, de modo que estas cifras no identifican por separado el efecto causal de cada perturbación. Los modelos y las bandas se conservaron tal como salieron del ajuste.

De las 560 filas finales, 359 fueron OK, 68 de bomba detenida, 27 con respaldo físico, 84 transitorias, 20 de señal inválida y 2 fuera de dominio. El híbrido se abstuvo en 133 filas y la física en 106. En cambio de régimen hubo 76 respaldos físicos. Los desgloses por calidad, régimen, marcha y rango del caudal medido están disponibles en el panel y en `periods.<período>.groups`. Los rangos de referencia <1, 1–<45, 45–<65 y ≥65 m³/h se usan exclusivamente para diagnóstico.

MAE es el promedio de |estimado − medido|, RMSE es la raíz del promedio del error cuadrático y el sesgo es el promedio de estimado − medido. `all.n` cuenta todas las filas del período, incluidas las inválidas y repetidas. `emitted` cuenta caudales publicados, `paired` cuenta pares con referencia y `interval_n` cuenta pares con banda. `common` usa exactamente las mismas filas para los tres enfoques.
