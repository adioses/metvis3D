# ERA5 de GRIB1 a NetCDF

El [lanzador de ERA5](../scripts/convert_grib1_to_netcdf.py) convierte una
ventana de reanálisis a un NetCDF. Usa los pares diarios GRIB1 de presión y
superficie, los prepara como GRIB2 por tiempo válido y reutiliza el
escritor de la librería de estandarización.

## Archivos de entrada

Con la [configuración de ERA5](../config/models/era5.yaml), los pares se
ubican en `data/raw/ERA5/`. Cada nombre repite la fecha del archivo en
formato `YYYYMMDD`.

| Sufijo | Plantilla | Contenido |
|---|---|---|
| `pl` | `ERA5-{date}-{date}-pl.grib` | Variables en niveles isobáricos. |
| `sl` | `ERA5-{date}-{date}-sl.grib` | Variables de superficie, alturas fijas, nivel medio del mar y columna atmosférica. |

Para preparar nuevos pares desde el Climate Data Store está disponible
[`scripts/download_era5.py`](../scripts/download_era5.py). El conversor
toma la cadencia esperada de `source.time_step_hours`, actualmente 3 h.
Use esa misma cadencia al preparar los datos para la ventana.

## Ventana y conversión

1. La ventana empieza en `--date` a la hora UTC `--init-hour`. El
   argumento `--forecast-hours` da la duración inclusiva en horas.
   Con una cadencia de 3 h, una ventana de 9 h pide cuatro tiempos.
2. El conversor localiza los pares diarios de la ventana. Si hay archivos
   del día anterior, también los revisa, ya que un mensaje acumulado puede
   quedar válido al inicio del primer día.
3. ecCodes selecciona los `paramId` del YAML por producto `pl` o `sl` y
   los traduce a GRIB2. Los mensajes se reúnen por `validityDate` y
   `validityTime` en archivos `ERA5_YYYYMMDD_HHMM.grib2`. Para los
   acumulados se usa el fin del intervalo de validez y se conservan los
   valores del período de origen.
4. El adaptador inventaría todos los tiempos retenidos. Cada variable
   isobárica que se escribirá debe tener un mensaje por tiempo y nivel.
   Para cada variable sin eje isobárico se comprueba un mensaje por
   tiempo. La librería requiere al menos tres archivos agrupados. Si el
   último tiempo carece de archivo agrupado, el lanzador lo informa y
   puede escribir la ventana hasta el tiempo anterior.
5. El NetCDF se publica después de finalizar la escritura. El lanzador usa
   GRIB2 temporales y deja el producto final en `data/standardized/` por
   defecto. El origen del eje `time` es el inicio UTC de la ventana,
   almacenado también en el atributo `forecast_date` del archivo.

El recorte `--area` es opcional. Se especifica como oeste, sur, este y
norte en grados. El escritor conserva la grilla y los niveles del
origen, aplica la convención de longitudes del YAML y usa el
[contrato NetCDF común](../context/standardize.md#contrato-netcdf).

## Variables y remapeos

`selected_variables` vincula cada nombre final del NetCDF con el producto
y el `paramId` de entrada. Después de traducir los mensajes se aplican las
reglas del centro ECMWF y las específicas de ERA5. Por ejemplo, el
geopotencial del producto `pl`, con `paramId=129` y firma GRIB2
`0-3-4`, se convierte en altura geopotencial en `gpm` para `hgtprs`.
Las reglas de nubosidad y precipitación se aplican cuando la firma
traducida coincide con la del YAML. Para el acumulado de precipitación,
compruebe el intervalo y las unidades contra el GRIB de origen.
[Configuración ERA5](../config/models/era5.yaml) y
[definiciones GRIB2](../config/grib2-definitions.yaml).

## Prueba con los datos disponibles

Desde la raíz del repositorio, convierta una ventana de prueba que cruce
medianoche. Los pares diarios del 17 y 18 de agosto de 2025 permiten
repetir esta comprobación en el entorno `metvis3d`.

~~~bash
conda run -n metvis3d python scripts/convert_grib1_to_netcdf.py \
  --date 20250817 --init-hour 18 --forecast-hours 9 \
  --area -79 -11 -75 -8 --output-directory outputs/validacion/era5

conda run -n metvis3d ncdump -v time,lev \
  outputs/validacion/era5/ecmwf-era5_20250817_18Z.nc
~~~

Se obtuvieron cuatro tiempos UTC, 18:00 y 21:00 del 17 de agosto y 00:00
y 03:00 del 18 de agosto, con 37 niveles y 11 variables meteorológicas.
También se verificaron las unidades de `hgtprs` y `spfhprs` y la
ausencia de cuantización adicional en `spfhprs`. Los pares de prueba
carecen de los campos para `vvelprs`, `tcdcclm` y `apcpsfc`. En este
caso, el lanzador advierte y escribe las variables disponibles.

Para aceptar un NetCDF final, compruebe que contiene todas las variables
del YAML, que cubre todos los tiempos solicitados y que cada campo
isobárico tiene los niveles requeridos en cada tiempo. Si incluye un
acumulado, compare su tiempo válido y su valor con el mensaje GRIB de
origen, incluido un caso que cruce medianoche. La comprobación de
acumulados está pendiente de una muestra que contenga precipitación.
