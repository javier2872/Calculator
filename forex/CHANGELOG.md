# Historial de cambios

## [0.1.1] - 2026-12-04

### Cambiado
- Inflación: los códigos `CPALTT01...` de la OCDE ya no existen en FRED. Nuevas series: IPC de EE. UU.
  (`CPIAUCNS`), IPC armonizado de Eurostat para EUR, CHF, NOK y SEK (`CP0000xx...086NEST`) y series de la OCDE
  `xxxCPIALL...MEI` para GBP, JPY, CAD, AUD y NZD (congeladas en el primer trimestre de 2025).
- Un dato que no se renueva deja de usarse: inflación tras 6 meses sin dato nuevo y tipos de interés tras 12
  (`MAX_STALE_MONTHS_CPI` y `MAX_STALE_MONTHS_RATE` en `config.py`).

## [0.1.0] - 2026-12-03

### Añadido
- Proyecto forex-research dentro del repositorio Calculator, sobre el paquete común `trading_core`.
- Datos: 10 monedas del G10 y 9 pares frente al dólar (IB), tipos interbancarios a 3 meses e inflación (FRED),
  importación por CSV.
- Modelo de mercado con cruces y carry; motor de simulación con costes por par; catálogo de 24 estrategias y
  laboratorio (`forex-data lab`) con la metodología del proyecto del Ibex; `forex-data positions`.
- Scripts del primer análisis en `research/`, documentación y bitácora.
