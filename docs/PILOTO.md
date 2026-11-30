# Qué hace falta para probar una bomba real

Gonzalo necesitaría un período autorizado de observación paralela, con la estimación fuera de los lazos de control y el caudalímetro instalado durante entrenamiento, calibración y prueba.

- **Equipo y circuito.** Identificar bomba, impulsor instalado, variador y velocidad nominal. Obtener la curva del fabricante y sus límites de operación continua, caudal mínimo, rango de rpm, temperatura del agua y condiciones de succión. Revisar válvula de retención y modos de circulación con la bomba detenida.
- **Geometría e instrumentación.** Ubicar en el P&ID ambas tomas, sus cotas, diámetros y todas las derivaciones. Registrar si la presión es absoluta o manométrica. Confirmar que el caudalímetro cubre el total, su certificado, rango, incertidumbre, filtrado y fecha de calibración.
- **Histórico.** Exportar UTC o zona explícita, marcha, rpm reales, presiones, referencia, calidad, tiempos de adquisición y recepción. Incluir los diferentes turnos, niveles, posiciones de válvula, estados de limpieza, arranques, paradas y zonas extremas autorizadas. Registrar qué campañas se repiten.
- **Criterio de aceptación.** Acordar previamente error máximo, sesgo, disponibilidad y cobertura por zona de operación. Separar campañas cronológicas, congelar la configuración y comparar en un período posterior. Revisar en particular la deriva del instrumento y los puntos emitidos junto a los límites.

Un puente OT/IT puede exportar los tags con la cabecera de [ot-predict.csv](../examples/ot-predict.csv). Importar esa copia con el mapeo documentado. La aplicación trabaja en lectura local, sin conexión de escritura al PLC. La evidencia de este repositorio corresponde al proceso ficticio. La precisión de planta, el uso para protección o control y el reemplazo del caudalímetro requerirían otra validación.
