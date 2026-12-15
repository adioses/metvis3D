# ERA5 desde el CDS hasta NetCDF

La obtención de datos de ERA5 separa el envío de solicitudes y la descarga.
Después de reunir los bloques GRIB1 de presión y superficie, el conversor
prepara un GRIB2 por tiempo válido y reutiliza el escritor NetCDF de la
estandarización. Ejecute los comandos desde la raíz del repositorio con el
ambiente Conda `metvis3d` activo. [Guía de estandarización](../standardize.md).

## Enviar solicitudes al CDS

Configure las credenciales de su cuenta del Climate Data Store (CDS) en
`~/.cdsapirc`. Indique la primera y la última fecha UTC en formato
`AAAA-MM-DD`. Las fechas se incluyen en la solicitud y la inicial debe ser
anterior a la final. El destino debe admitir escritura.

```bash
python scripts/submit_era5.py \
  --start-date 2023-03-04 --end-date 2023-03-05 \
  --output-directory data/raw/ERA5/ejemplo
```

El envío solicita las 24 horas de cada día y toma las variables, los
niveles de presión y el dominio del YAML de ERA5. Con
`--area OESTE SUR ESTE NORTE` puede cambiar el dominio. Se envía una
solicitud de presión (`pl`) y otra de superficie (`sl`) por bloque. Si
alguno de los dos productos supera el límite estimado por el CDS, el
lanzador divide el rango en bloques más cortos con las mismas fechas para
ambos productos. [Configuración de ERA5](configuration.md#reanálisis-era5) ·
[Script de envío](../../scripts/submit_era5.py).

El lanzador guarda cada identificador del CDS en `solicitudes.json` dentro
del destino. Si vuelve a ejecutar el envío con la misma selección,
conserva las solicitudes que ya tienen identificador. Si un envío quedó
registrado sin identificador, el lanzador se detiene y pide revisar
**Your requests** en el CDS. Use otra carpeta para solicitar una selección
distinta.

## Descargar los bloques disponibles

Pase el registro al descargador. Los archivos se guardan en la misma
carpeta que `solicitudes.json`.

```bash
python scripts/download_era5.py \
  --requests data/raw/ERA5/ejemplo/solicitudes.json
```

El descargador guarda los trabajos listos y avisa cuáles siguen en espera.
Vuelva a ejecutar el mismo comando hasta que informe que la descarga está
completa. Los archivos ya descargados se conservan. [Script de descarga](../../scripts/download_era5.py).

## Convertir los bloques

Cada par cubre el mismo rango de fechas UTC, ambas inclusive. Los nombres
registran la fecha inicial y final en el formato `AAAAMMDD`.

| Producto | Nombre del archivo | Contenido |
|---|---|---|
| `pl` | `ERA5-AAAAMMDD-AAAAMMDD-pl.grib` | Variables en niveles isobáricos. |
| `sl` | `ERA5-AAAAMMDD-AAAAMMDD-sl.grib` | Variables de superficie, alturas fijas, nivel medio del mar y columna atmosférica. |

Pase la carpeta de esos pares a `--input-directory`. Con esa opción sola,
el conversor procesa desde el inicio del primer bloque hasta el último
tiempo esperado del bloque final. Para seleccionar una ventana, use juntos
`--date`, `--init-hour` y `--forecast-hours`. El ejemplo restringe la
conversión al 4 de marzo, de 00 a 23 UTC, con la cadencia horaria del YAML
versionado.

```bash
python scripts/convert_grib1_to_netcdf.py \
  --input-directory data/raw/ERA5/ejemplo \
  --date 20230304 --init-hour 00 --forecast-hours 23
```

La conversión exige al menos tres tiempos válidos y un par por cada bloque
que cubre la ventana. Se detiene si los bloques tienen huecos o
solapamientos, falta un producto o alguno de los dos productos carece de
un tiempo solicitado. El inicio y el horizonte inclusivo se ajustan a la
cadencia de `download.time_step_hours`. Use `--model-configuration` para
indicar otro YAML y `--output-directory` para elegir el destino del NetCDF.
El valor predeterminado es `data/standardized/`. El destino debe quedar
fuera de la carpeta de origen y de `data/raw/`.
[Script de conversión](../../scripts/convert_grib1_to_netcdf.py) ·
[Opciones comunes de estandarización](../standardize.md#opciones-comunes).

## Tiempos, variables y remapeos

ecCodes traduce a GRIB2 los mensajes disponibles de la ventana y los reúne
por `validityDate` y `validityTime` en un archivo temporal
`ERA5_AAAAMMDD_HHMM.grib2` por tiempo válido. El tiempo válido de los
acumulados corresponde al final de su intervalo. Consulte el GRIB de origen
para interpretar ese intervalo y sus unidades.

El envío usa `selected_variables` para elegir qué campos solicitar al CDS.
El escritor NetCDF aplica las reglas de remapeo a las firmas GRIB2 presentes.
Las reglas de ERA5 tienen precedencia sobre las del centro para una misma
firma. El geopotencial de niveles isobáricos (`paramId=129`, firma `0-3-4`)
se escribe como altura geopotencial `hgtprs` en `gpm`.
[Configuración de remapeos](configuration.md#definiciones-locales-y-remapeos).

El adaptador registra en `forecast_date` el inicio UTC de la ventana
convertida. Esa fecha y hora sirven de origen para `time` e identifican la
ventana en el nombre del NetCDF. El archivo aparece en el destino una vez
terminada la escritura. El recorte opcional, la grilla nativa y la convención
de longitudes siguen las reglas del contrato.
[Contrato NetCDF](../../context/standardize.md#contrato-netcdf) ·
[Organización GRIB2 y referencia temporal](grib2-description.md#adaptación-de-era5).
