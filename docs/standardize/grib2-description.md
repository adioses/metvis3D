# Características de los datos GRIB2 y diseño del inventario

Los datos de pronóstico provienen de modelos numéricos que calculan la
evolución del estado atmosférico desde una inicialización común. El
conversor de MetVis3D aprovecha la organización con que los productos
configurados entregan las salidas de esa corrida.
[Conversor GRIB2](../../src/standardize/grib2_to_netcdf.py).

## Tiempo válido, grilla y cobertura de los campos

- **Un GRIB2 por tiempo válido.** Cada archivo reúne los mensajes de un
  mismo instante de validez. Los mensajes pueden representar distintas
  variables, niveles o intervalos estadísticos. El tiempo válido de cada
  archivo corresponde a la inicialización de la corrida más su plazo.
- **Una grilla geográfica rectangular por corrida.** Los mensajes
  comparten dominio, grilla y orden de los puntos. El conversor obtiene
  los ejes del primer mensaje de la corrida y aplica a todas las matrices
  los mismos índices de recorte y orden longitudinal.
- **Cobertura temporal y vertical definida por el producto.** Los campos
  persistentes se publican en todos los plazos de salida y cada perfil mantiene
  los niveles definidos para ese campo. Los acumulados y promedios que
  requieren un intervalo se publican desde el primer plazo en que el
  intervalo está disponible. Algunos campos se publican únicamente en el
  tiempo inicial. Estos patrones determinan en qué tiempos y niveles se
  encuentra cada campo.

## Inventario de la corrida

En la revisión inicial, WGRIB2 consulta el primer mensaje de cada archivo,
que representa su tiempo válido y su grilla. El conversor verifica que los
tiempos válidos sean únicos y contrasta entre archivos el dominio, las
dimensiones, la plantilla de grilla y, en pronóstico, la referencia de
inicialización.

Para definir el esquema de salida, el conversor ordena los archivos por
tiempo válido y lee todas las cabeceras del primero, el segundo y el último.
Por ello requiere al menos tres archivos.

| Archivo | Qué aporta a la definición |
|---|---|
| Primero | Campos y niveles de inicio, incluidos los campos exclusivos de ese tiempo cuando existen. |
| Segundo | Campos del primer intervalo, como los acumulados o promedios que empiezan después de la inicialización. |
| Último | Campos y niveles presentes en el extremo del horizonte solicitado. |

Las tres lecturas reúnen los grupos de variables y niveles a partir de los
patrones de salida del producto. Así se evita un inventario de todos los
mensajes de la corrida antes de escribir el NetCDF. Una variable que aparece
solo en un plazo intermedio fuera de la muestra queda fuera del esquema.
Para una variable seleccionada, un mensaje cuyo nivel isobárico falta en
el eje `lev` definido por la muestra produce un error de escritura.

### Agrupación de mensajes en variables NetCDF

A partir del inventario de WGRIB2, el conversor aplica la lógica de
agrupación del script `g2ctl` de NOAA/NCEP. Agrupa los mensajes por firma
del parámetro, nombre breve, sufijo vertical y tipo de procesamiento
estadístico. Así, los mensajes de temperatura en distintos niveles de
presión forman una sola variable NetCDF, `tmpprs`, que conserva sus
niveles en el eje `lev`. El proceso estadístico se incorpora al nombre
cuando hace falta distinguir dos grupos con el mismo nombre base.
[Referencia de `g2ctl` de NOAA/NCEP](https://www.cpc.ncep.noaa.gov/products/wesley/g2ctl.html) ·
[Del inventario al nombre NetCDF](grib2-inventory.md#del-inventario-al-nombre-netcdf).

## Cómo se usa el inventario al escribir

El esquema se define antes de crear el NetCDF. Durante la escritura,
WGRIB2 lee las cabeceras de cada archivo para localizar los mensajes de las
variables seleccionadas y PyGRIB lee sus matrices por número de mensaje.
El escritor asigna a cada mensaje el tiempo válido de su archivo y usa el
nivel del mensaje para ubicar las matrices isobáricas. El reporte Markdown
reutiliza la revisión inicial y presenta los grupos detectados en los tres
archivos muestreados.
[Guía de inventario](grib2-inventory.md#generar-el-reporte-de-una-corrida).

## Adaptación de ERA5

ERA5 es un reanálisis. Cada bloque de fechas tiene un GRIB1 de presión y
otro de superficie. La preparación traduce los mensajes de los dos
productos y los reúne en un GRIB2 por fecha y hora de validez. El escritor
común recibe un archivo por tiempo válido y conserva esos tiempos en el
NetCDF.

En pronóstico, `forecast_date` identifica la inicialización de la corrida.
Para ERA5, el adaptador fija ese atributo al inicio UTC de la ventana
solicitada, que también determina la referencia de `time` y la fecha y
hora del nombre del NetCDF. [Preparación de ERA5](era5-grib1.md).

## Cambios de fuente o del conversor

Al incorporar una fuente o modificar la lectura, compruebe la homogeneidad
del tiempo válido y la grilla en todos los mensajes de cada archivo con
`wgrib2 -one_line -T -VT -grid archivo.grib2`. Contraste los
grupos y niveles de la muestra con el inventario de la corrida completa.
La revisión debe cubrir los campos exclusivos del inicio y el primer
tiempo en el que aparecen los campos de intervalo. Si cambia la
representación de los tiempos, las grillas o los campos, identifique qué
etapa usa esa propiedad antes de modificar el inventario o la escritura.
[Inspección de cabeceras](grib2-inventory.md#inspeccionar-un-archivo).
