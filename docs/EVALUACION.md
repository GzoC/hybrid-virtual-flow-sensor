# Evaluación y dominio de aplicación

La demo de semilla 3701 tiene veinte corridas completas de 140 registros. R01–R10 se usan para entrenar, R11–R14 para calibrar, R15–R18 para prueba final y R19–R20 para el cambio de régimen. El cambio está fijado en el generador. Las particiones y sus extremos UTC constan en el JSON del modelo. Cada corrida tiene sus propios niveles operativos, resistencia y sesgo. En históricos propios, agrupar las repeticiones de una campaña antes de hacer los cortes.

Cada corrida empieza con cadencia inicial y la historia vacía, aunque la campaña anterior termine un día antes. La cronología global sigue prohibiendo tiempo descendente, corridas discontinuas e instantes compartidos. Un hueco dentro de la corrida invalida la muestra y reinicia la espera. Los duplicados se descartan sin modificar la historia de la primera copia.

En marcha se observa la ventana causal de `settling_s` (15 s). Se requieren tanto una ventana completa como una amplitud máxima (máximo menos mínimo) de 100 rpm en velocidad y de 3,5 m en altura. Los límites son `rpm_step` y `head_step_m` en la configuración de proceso. Se conserva la última muestra anterior o igual al borde izquierdo para cubrir los 15 s también cuando hay pequeñas variaciones de cadencia. Un escalón mantiene el transitorio hasta que sale de la ventana. Una rampa sostenida puede exceder el límite aun con pasos individuales pequeños. Una meseta con ruido dentro de ambos límites vuelve a ser admisible. Una rampa suficientemente lenta puede seguir dentro del umbral. Son supuestos fijados del banco, previos a la prueba y sin ajuste a sus resultados. La parada aislada mantiene su propia regla.

Los dos modelos de boosting de árboles reciben idénticas variables (rpm, presión de succión, presión de descarga y altura diferencial). Marcha interviene en el supervisor común. Se usan 60 árboles y tasa 0,08. Se elige profundidad 2 o 3 para cada modelo por MAE en dos validaciones progresivas internas. En la demo se ajusta con R01–R05 y se valida en R06, y luego se ajusta con R01–R09 y se valida en R10. El reajuste final usa todas las observaciones de entrenamiento admisibles. La selección no consulta los períodos posteriores. `meta.cv` guarda pliegues, puntuaciones y profundidad elegida.

La curva física se fija de antemano. El objetivo residual de una fila es Q_medido − Q_físico y la salida híbrida es Q_físico + residual_estimado. Ninguna etiqueta interviene en Q_físico. Los identificadores, tiempos absolutos, objetivos y variables ocultas se excluyen de ambas matrices de aprendizaje. La caja de mínimos y máximos ML se obtiene de filas admisibles de entrenamiento. Estar dentro de esa caja no asegura que la combinación o el régimen sean conocidos.

### Emisión e incertidumbre

Ante una entrada inválida, una transición detectada o una inversión fuera de dominio, los campos de estimación quedan vacíos. Si la física es válida y el punto sale de la caja ML, se publica exclusivamente la física con su propia banda. Si la salida de un árbol excede los límites de caudal, se retira esa salida y el motivo lo indica. Una parada aislada comprobada usa la regla de cero común a los tres métodos. Los desgloses de marcha permiten estudiar por separado la contribución de esas filas.

Para cada enfoque y estado (marcha/parada), ordenar los errores absolutos de calibración y usar el elemento de rango **ceil((n + 1) × 0,90)**, contado desde 1. La banda es la estimación ± ese radio, en m³/h. Se requiere n ≥ 20 y rango ≤ n. Si faltan muestras se declara «intervalo no disponible». En la demo hay 388 muestras de calibración en marcha para física y 387 para los modelos ML. Hay 68 detenidas para cada método. El intervalo detenido puede extenderse por debajo de cero por la simetría del método. Los límites se publican íntegros. La cobertura empírica se mide sólo donde existen banda y referencia. El nivel nominal carece de garantía bajo dependencia temporal o deriva.

### Salida operativa

`periods.<período>.operational` puntúa `estimate` y la banda del modelo seleccionado en esa fila. Las fuentes son excluyentes. En prueba final hubo **356 híbridas + 27 físicas + 68 paradas = 451 emisiones**. En cambio de régimen hubo **115 + 76 + 34 = 225**. El CSV expone `estimate_source`, `estimate_low` y `estimate_high`. Tanto el valor como los límites quedan vacíos en una abstención. Al inspeccionar una fila, el panel indica su procedencia.

| Período · salida | Emitidas antes → ahora | MAE antes → ahora (m³/h) | Cobertura antes → ahora |
|---|---:|---:|---:|
| Final · física | 454 → 451 / 560 | 2,7178 → 2,7196 | 96,92 → 96,90 % |
| Final · híbrida | 427 → 424 / 560 | 0,5906 → 0,5934 | 91,33 → 91,51 % |
| Final · operativa | 454 → 451 / 560 | 0,7387 → 0,7422 | 91,85 → 92,02 % |
| Cambio · física | 226 → 225 / 280 | 0,7031 → 0,6958 | 99,12 → 99,11 % |
| Cambio · híbrida | 150 → 149 / 280 | 2,2901 → 2,2702 | 29,33 → 29,53 % |
| Cambio · operativa | 226 → 225 / 280 | 1,7813 → 1,7659 | 53,10 → 53,33 % |

Los totales de filas y las corridas reservadas se conservaron. Tres observaciones finales y una del cambio pasaron de OK a transitorias con el criterio de ventana completa. El nuevo ajuste y la calibración se ejecutaron con el mismo criterio y semilla. La tasa de abstención operativa quedó en 19,46 % y 19,64 % respectivamente. Las anchuras medias de banda operativa fueron 3,23 y 5,07 m³/h.

En las filas comunes de la prueba final (424), los MAE de física, ML directo e híbrido fueron 2,70, 3,03 y 0,59 m³/h. En el cambio (149), fueron 0,65, 2,66 y 2,27. La física tuvo sesgo medio de −0,01 m³/h en sus emisiones del cambio y el híbrido de +2,10 m³/h en las suyas. La corrección aprendida perdió vigencia cuando cambiaron a la vez la altura de la bomba, la resistencia y la deriva. El ensayo no separa el efecto causal de cada perturbación.

### Identidad y denominadores

La reproducción histórica exige el SHA-256 del CSV completo y el mismo objeto de mapeo registrado durante el ajuste (orden de claves indiferente). El cálculo y la huella leen los mismos bytes. Incluso cambiar finales de línea exige volver a usar el original. `--future` admite otro CSV y mapeo con la misma referencia de presión, siempre que todos sus instantes sean estrictamente posteriores al último bloque registrado, incluido el de cambio. Cada informe conserva `evaluation_mode`, el SHA-256 de evaluación y su mapeo efectivo.

MAE promedia |estimado − medido|, RMSE es la raíz del promedio del error cuadrático y el sesgo promedia estimado − medido. `n` cuenta las filas del período, `emitted` las estimaciones, `abstained` las abstenciones y `paired` los pares con referencia. `interval_rows` cuenta emisiones con banda y determina el ancho medio. `interval_n` cuenta bandas con referencia y determina la cobertura. Las filas comunes exigen referencia y emisión simultánea de los tres modelos. Los desgloses por régimen, marcha, calidad y caudal medido se conservan en `groups`.
