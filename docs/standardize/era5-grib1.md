# ERA5 de GRIB1 a NetCDF

El lanzador prepara archivos GRIB2 por tiempo válido a partir de los pares
diarios de ERA5 y reutiliza el escritor NetCDF de la estandarización.
[Comando de conversión](../standardize.md#convertir-una-ventana-era5).

## Archivos de entrada

Con la configuración versionada, los pares se ubican en `data/raw/ERA5/`.
Cada plantilla repite la fecha UTC del archivo en formato `YYYYMMDD`.
[YAML de ERA5](../../config/models/era5.yaml).

| Producto | Plantilla | Contenido |
|---|---|---|
| `pl` | `ERA5-{date}-{date}-pl.grib` | Variables en niveles isobáricos. |
| `sl` | `ERA5-{date}-{date}-sl.grib` | Variables de superficie, alturas fijas, nivel medio del mar y columna atmosférica. |

El descargador del proyecto prepara los pares desde el Climate Data Store.
Ajuste `--frequency-hours` a `source.time_step_hours` del YAML que usará
para convertir la ventana. [Descargador ERA5](../../scripts/download_era5.py).

## Ventana y conversión

1. El lanzador construye la lista de tiempos UTC desde `--date` y
   `--init-hour` hasta el horizonte inclusivo de `--forecast-hours`. Usa la
   cadencia del YAML.
2. Localiza los pares diarios de la ventana. Revisa también los archivos
   disponibles del día previo, porque un acumulado puede terminar al
   comienzo del primer día solicitado.
3. ecCodes selecciona los `paramId` de `pl` y `sl` y traduce los mensajes a
   GRIB2. Los mensajes de ambos productos se reúnen por `validityDate` y
   `validityTime` en un archivo temporal `ERA5_YYYYMMDD_HHMM.grib2` por
   fecha y hora de validez. Los acumulados se asignan al fin de su
   intervalo de validez y conservan los valores del período de origen con
   el remapeo de unidades que corresponda.
4. El lanzador exige un archivo agrupado por tiempo solicitado. Si falta
   solo el tiempo final, informa la omisión y puede escribir hasta el tiempo
   anterior. La conversión sigue requiriendo al menos tres archivos
   agrupados. Si falta un tiempo anterior al extremo final, se detiene.
5. El adaptador conserva los tiempos válidos y escribe el NetCDF mediante
   el conversor común. En este reanálisis, `forecast_date` registra el
   inicio UTC de la ventana solicitada. Esa fecha y hora sirven de origen
   para `time` e identifican la ventana en el nombre del NetCDF. El archivo
   se coloca en el destino una vez terminada la escritura.

El recorte opcional, la grilla nativa y la convención de longitudes siguen
las reglas comunes. [Contrato NetCDF](../../context/standardize.md#contrato-netcdf) ·
[Organización GRIB2 y referencia temporal](grib2-description.md#adaptación-de-era5).

## Variables y remapeos

`selected_variables` asocia cada nombre final con un producto y un
`param_id`. Después de la traducción, el escritor aplica los remapeos
correspondientes a las firmas GRIB2 presentes. Las reglas de ERA5 tienen
precedencia sobre las del centro cuando coinciden en la misma firma.
Por ejemplo, el geopotencial de `pl` (`paramId=129`, firma `0-3-4`) se
escribe como altura geopotencial `hgtprs` en `gpm`.
[Configuración de remapeos](configuration.md#definiciones-locales-y-remapeos).

Revise los tiempos, variables y niveles que necesite antes de usar el
NetCDF. Para interpretar un acumulado, consulte su intervalo y unidades
en el GRIB de origen.
