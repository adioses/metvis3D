# Estandarización de datos meteorológicos

La estandarización prepara un NetCDF común por corrida de pronóstico o ventana
de reanálisis. El NetCDF se puede usar de forma independiente y sirve como
entrada para la animación en el flujo estandarización → animación → sitio web.

## Entradas y tiempos

- **Pronóstico GRIB2.** Se requieren al menos tres archivos de una corrida,
  con una referencia de inicialización, un dominio y una grilla comunes. Cada
  archivo corresponde a un tiempo válido distinto. El lanzador calcula los
  archivos esperados con la fecha, el ciclo UTC y el horizonte inclusivo según
  el calendario del modelo. La conversión se detiene si falta un archivo
  esperado. [Características de los datos GRIB2](../docs/standardize/grib2-description.md).
- **Reanálisis ERA5.** El envío al CDS y la descarga son pasos separados
  vinculados por `solicitudes.json`. Cada bloque de fechas debe contener
  los GRIB1 de presión y superficie. Los bloques deben cubrir sin huecos ni
  solapamientos la ventana que se va a convertir. El adaptador prepara un
  GRIB2 por tiempo válido y reutiliza el escritor común. La referencia es
  el inicio UTC de la ventana seleccionada.
  [Envío, descarga y conversión de ERA5](../docs/standardize/era5-grib1.md).

## Contrato NetCDF

El archivo declara `Conventions=CF-1.10`.

| Aspecto | Regla |
|---|---|
| Nombre e identidad | `{center}-{model}_{YYYYMMDD}_{HH}Z.nc`. Los atributos globales `center` y `model` identifican la fuente. `forecast_date` registra la inicialización UTC del pronóstico o el inicio UTC de la ventana ERA5 y fija la fecha y hora del nombre. También se registran `domain` y `longitude_convention`. |
| Tiempo | `time` contiene los tiempos válidos en orden cronológico, expresados en horas transcurridas desde la referencia registrada en `forecast_date`. La dimensión es ilimitada. |
| Presión | Si hay campos isobáricos, `lev` conserva los niveles nativos en orden de mayor a menor presión, con `units=millibars`, `standard_name=air_pressure` y `positive=down`. |
| Grilla | `latitude` y `longitude` son ejes de la grilla geográfica rectangular, en `degrees_north` y `degrees_east`. El conversor ordena las columnas junto con sus longitudes. El recorte opcional selecciona puntos nativos de la grilla sin interpolación ni remuestreo. |
| Dimensiones | Los campos isobáricos usan `(time, lev, latitude, longitude)`. Los demás campos admitidos tienen una sola descripción vertical y usan `(time, latitude, longitude)`. |
| Precisión | Las variables se escriben como `float32` con compresión `zlib` y `least_significant_digit=2` por defecto. El YAML puede indicar otra precisión o desactivar la cuantización adicional por variable. |
| Identidad del campo | Cada variable registra la firma en `parameter_signature`, el centro y las tablas en `parameter_info`, la superficie en `surface_code` y `surface_name`, y el proceso en `statistical_process`. Cuando se aplica un remapeo, se registran su factor y desplazamiento. El intervalo de un campo estadístico se consulta en el GRIB de origen. |
| Datos ausentes | El conversor usa el bitmap original para identificar las celdas ausentes de un mensaje GRIB2. Esas celdas y las posiciones sin mensaje quedan con el valor declarado en `_FillValue` y `missing_value`. |

## Entrega a animación

La estandarización conserva los tiempos válidos nativos y admite intervalos
variables. Para animar, seleccione una corrida o ventana con paso uniforme que
incluya los campos, niveles y unidades requeridos por la receta. Los valores
ausentes se conservan en la entrega. [Reglas de animación](animation.md).

La [guía de estandarización](../docs/standardize.md) describe cómo ejecutar
los lanzadores y enlaza las referencias de configuración e inventario.
