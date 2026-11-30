# De las presiones al caudal

Una bomba centrífuga con variador trasiega agua por un único ramal industrial ficticio. Los transmisores están junto a las bridas de succión y descarga. Las secciones de las tomas tienen el mismo diámetro interior, sin derivación entre ellas, y sus centros están a igual cota. Las velocidades medias y las elevaciones se cancelan al aplicar el balance de energía. La altura general es Δp/(ρg) + Δ(v²)/(2g) + Δz. Con esta geometría resulta **H = (p₂ − p₁)/(ρg)**, en m. Para otras geometrías habría que incorporar esos términos. [KSB, Head](https://www.ksb.com/en-global/centrifugal-pump-lexicon/article/head-1115612)

La demo usa presión manométrica. Otra fuente puede usar presión absoluta si ambos transmisores comparten referencia y se entrena el modelo con esa referencia. El mapeo convierte cada canal a Pa antes de la resta. La densidad es configurable y se considera constante. Se supone agua de baja viscosidad, fluido monofásico, flujo hacia delante, impulsor de diámetro fijo y operación sin cavitación. El margen de NPSH y la idoneidad de la bomba quedan pendientes de ingeniería específica.

## Curva nominal suministrada

| Parámetro | Valor de la demo | Procedencia |
|---|---:|---|
| ρ | 998 kg/m³ | Supuesto de agua de la demo |
| g | 9,80665 m/s² | Valor convencional de gravedad |
| n_ref | 1.800 rpm | Velocidad nominal elegida para el caso ficticio |
| H₀ | 42 m | Altura de cierre conceptual a n_ref |
| K | 42.000 s²/m⁵ | Coeficiente conceptual con Q en m³/s |
| Velocidad admitida en marcha | 900–1.950 rpm | Límite del banco |
| Caudal admitido en marcha | 0,005–0,035 m³/s | 18–126 m³/h |
| Escala admisible en ambas tomas | −50 a 800 kPa | Envolvente configurable de instrumentación |

Con Q en m³/s, H_ref(Q) = H₀ − KQ². Si s = n/n_ref, los puntos homólogos satisfacen Q ∝ n y H ∝ n² para el mismo impulsor. Luego H(Q,n) = s² H_ref(Q/s) = H₀s² − KQ². Las leyes de afinidad aproximan la semejanza hidráulica y pierden precisión ante cambios viscosos, pérdidas y cavitación. [KSB, Pump affinity laws](https://www.ksb.com/en-global/centrifugal-pump-lexicon/article/pump-affinity-laws-1117584)

Se verifica la velocidad, H ≥ 0 y (H₀s² − H)/K ≥ 0 antes de tomar la raíz positiva. La raíz debe pertenecer al intervalo de caudal configurado. Sólo entonces se convierte a m³/h. Una raíz con signo contrario contradiría la hipótesis de flujo hacia delante. La inversión se vuelve sensible a pequeños errores de presión cerca del cierre. Con otros impulsor, velocidad de referencia o fluido, revisar parámetros y límites. Si se cambia sólo la referencia algebraica de n₁ a n₂, H₀₂ = H₀₁(n₂/n₁)² y K se conserva.

No se ajustan coeficientes hidráulicos con las etiquetas. H₀ y K son entradas positivas de configuración. Los parámetros aprendidos corresponden a los árboles directo y residual. Los límites ML, registrados en `model.bounds`, son los mínimos y máximos de señales de entrenamiento válidas. El intervalo observado del caudalímetro aparece en `training_reference_range_m3h`.

## Parada y recirculación

La válvula de retención aísla el circuito al detenerse la bomba. El banco supone que el caudalímetro cubre todo el caudal bombeado, que no existe bypass ni circulación por gravedad o retorno y que el eje está a 25 rpm o menos con marcha desactivada. Sólo en esas condiciones el supervisor publica cero para los tres enfoques. Con `isolated_when_off=false` la parada da «flujo pasivo posible» y el caudal queda vacío. El umbral inferior de velocidad y el de caudal excluyen el tramo próximo al cierre, donde la recirculación interna y el calentamiento harían dudosa la curva. La selección de estos límites para planta requiere la curva específica del fabricante.
