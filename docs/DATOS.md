# Contrato de adquisición e inferencia

CSV UTF-8, delimitado por comas, punto decimal y cabecera única. Cada fila representa lo que estaba disponible al instante indicado. El [mapeo OT/IT](../examples/ot-mapping.json) define las columnas de origen. Las columnas adicionales se ignoran. En la simulación se conservan para diagnóstico.

| Campo lógico | Convención | Tratamiento |
|---|---|---|
| timestamp | ISO 8601 con zona, orden creciente de disponibilidad | Se convierte a UTC. Una inversión rompe el archivo. La primera copia de un instante se conserva y las repeticiones se abstienen. |
| pump_running | 0/1 o false/true | Estado real de marcha. Un valor desconocido invalida la fila. |
| speed_rpm | rpm reales del eje/realimentación del variador | Una consigna no cumple el contrato. Una lectura ausente, negativa o no finita invalida la fila. |
| suction_pressure, discharge_pressure | Pa, kPa o bar en cada canal | Declarar conjuntamente gauge o absolute. Revisar cero, escala y toma física. |
| reference_flow | m3/h o m3/s | Caudalímetro total, antes de derivaciones. Obligatorio como columna para ajustar/evaluar. Una etiqueta ausente o inválida se excluye del cálculo del error. Opcional en inferencia. |
| quality | 1/true/good indica buena | Si se mapea, cualquier otro valor invalida la observación. Usar el peor estado de los canales necesarios. |
| age_s | Edad máxima de los canales necesarios en segundos | Si se mapea, fuera de [0,8] s o vacía provoca abstención en la configuración base. |
| run_id | Corrida completa y contigua | Se utiliza para cortes y reinicios de historia. Si falta en el mapeo se agrupa por día UTC. |
| regime, fault | Descripción observada o sintética | Opcionales, sólo para desglosar la evaluación. |

Si la fuente carece de calidad o edad, eliminar ese campo **del mapeo** y registrar la limitación. El programa comprueba presencia, escala y cadencia. Un valor retenido con buena marca temporal puede pasar estos controles. Una columna configurada y ausente es un error de estructura. El JSON del modelo conserva el mapeo usado. Si las corridas cruzan medianoche o comparten un mismo ensayo, agrupar por campaña completa mediante `run_id` antes de entrenar.

### Tiempo y calidad

La primera muestra de cada corrida inicia su propia cadencia. La demo usa un período de 5 s. Una desviación mayor al 10 % invalida esa muestra. Un paso mayor a 1,5 períodos se marca como hueco. No se rellenan filas ni se corrige a posteriori el primer paquete duplicado. Si se pierde una adquisición completa, el porcentaje de emisión se calcula sobre filas recibidas y la irregularidad queda en el próximo registro. Para medir disponibilidad de calendario hay que contabilizar además los instantes sin registro.

En planta sincronizar reloj del historiador, VFD y caudalímetro. Conservar tiempo del sensor y de recepción. A cada instante de decisión asociar únicamente los últimos valores **ya recibidos** y calcular `age_s` como la mayor diferencia entre decisión y adquisición. Identificar retraso de transporte, filtrado y ubicación del medidor con cambios conocidos registrados durante entrenamiento. La demo usa un medidor alineado, sin corrección aprendida. El paquete atrasado reutiliza la descarga de tres muestras atrás y declara 15 s de antigüedad. Un desplazamiento de etiqueta para otro medidor debe justificarse y fijarse en entrenamiento antes de congelar los cortes. Nunca adelantar una presión futura.

Un medidor aguas abajo de una derivación sólo mide la rama que lo atraviesa. Si hay recirculación externa, el total bombeado incluye su retorno. Documentar el P&ID, escoger una sección representativa o medir y reconciliar todas las ramas antes de usar una señal como referencia.

### Simulación

Cada corrida contiene tres etapas de velocidad y resistencia, arranque y parada. El punto de equilibrio resuelve la intersección de una bomba con término lineal y cuadrático y un sistema con altura estática y pérdidas RQ². El caudal sigue ese equilibrio con constante de tiempo de 3,5 s. La retención cierra si la bomba ya no vence la carga estática. Las últimas dos corridas añaden pérdida de altura, más resistencia, velocidad elevada y deriva mayor. La intersección de curvas y el papel de la resistencia siguen la formulación de [KSB, System characteristic curve](https://www.ksb.com/en-global/centrifugal-pump-lexicon/article/system-characteristic-curve-1116274).

La velocidad tiene ruido típico de 2 rpm. Cada transmisor de presión tiene ruido de 650 Pa. La descarga suma un sesgo constante por corrida (desviación de 450 Pa) y una deriva que llega aproximadamente a 1 o 4 kPa. El caudalímetro simulado añade ruido de 0,75 m³/h y tiene tope instrumental inferior en cero. Estos parámetros son ilustrativos. `true_flow_m3h` es la verdad interna previa al ruido. `resistance`, `speed_stage`, `sensor_bias_pa`, `sensor_drift_pa` y `shift` permiten auditar el ensayo. `fault` distingue ausencia, mala calidad, repetición, atraso, hueco y condición del sensor. El ajuste y el cálculo de métricas usan exclusivamente `reference_flow` como etiqueta.

### Salidas

| Columnas CSV | Significado |
|---|---|
| timestamp, run_id, regime, fault, pump_running | Instante UTC, agrupaciones y estado original |
| speed_rpm, head_m | Velocidad observada y diferencial convertido. Pueden conservar una lectura de calidad insuficiente para explicar por qué se rechazó. |
| reference | Referencia medida en m³/h, vacía si falta |
| physical, direct, hybrid | Caudal de cada enfoque en m³/h. Una celda vacía indica abstención. |
| physical_low/high, direct_low/high, hybrid_low/high | Dos columnas por enfoque, con los límites de su propia calibración |
| selected_model, estimate, interval_status | Fuente operativa, estimación y disponibilidad de su banda. Para leer sus límites usar el prefijo de selected_model. |
| estimate_source, estimate_low, estimate_high | Procedencia operativa (hybrid, physical o stopped) y banda de la salida seleccionada. Las tres celdas quedan vacías en una abstención. |
| status, reason, unit, model_id | Estado, motivo concreto, unidad e identificador del modelo y configuración |
| period | Sólo en evaluación, identifica test, shift o future |

`metrics.json` contiene procedencia declarada, modo de evaluación, mapeo efectivo, hash SHA-256 de la entrada, metadatos del modelo y métricas por período. `validate-data` devuelve código 2 ante un error estructural con archivo, campo y causa. Una serie legible con incidencias devuelve código 0 y un inventario de hallazgos por línea. El [CSV inválido](../examples/invalid.csv) contiene una marca temporal sin zona.
