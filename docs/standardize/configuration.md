# Configuración de la estandarización

Los YAML de [`config/models/`](../../config/models) describen los datos de
origen y la selección de los campos. Las equivalencias entre firmas GRIB2
y variables de salida se declaran en
[`config/grib2-definitions.yaml`](../../config/grib2-definitions.yaml).

## Modelos de pronóstico

El lanzador carga `config/models/<modelo>.yaml` a partir de `--model`.
Hay configuraciones para [GFS](../../config/models/gfs.yaml),
[IFS](../../config/models/ifs.yaml), [ETA](../../config/models/eta.yaml) y
[WRF](../../config/models/wrf.yaml).

| Clave | Uso |
|---|---|
| `model.id`, `model.center` | Identifican el modelo y el centro productor en el NetCDF. El centro determina qué reglas de remapeo se aplican. |
| `source.directory_template` | Carpeta de la corrida, relativa a la raíz del repositorio. Admite `{date}` y `{cycle_hour}`. |
| `source.file_template` | Nombre de cada GRIB2. Admite `{date}`, `{cycle_hour}` y `{forecast_hour}`, con formato de relleno como `{forecast_hour:03d}`. |
| `source.forecast_schedule` | Lista de tramos con `first_hour`, `last_hour` y `step_hours`. Se incluyen los plazos de cada tramo que coinciden con su paso. El horizonte solicitado debe coincidir con uno de esos plazos. |
| `selected_variables` | Lista de nombres finales del NetCDF en minúsculas, por ejemplo `tmp2m` y `tmpprs`. La selección se aplica después del remapeo y la normalización de nombres. |

Si faltan algunas de las variables solicitadas, el conversor advierte
cuáles faltan y escribe las disponibles. Si falta toda la selección, la
conversión se detiene.

## Reanálisis ERA5

| Clave | Uso |
|---|---|
| `model.id`, `model.center` | Identifican el reanálisis y su centro productor. |
| `download.product_type` | Tipo de producto solicitado al CDS. La configuración versionada usa `reanalysis`. |
| `download.area` | Dominio de descarga en grados, en el orden oeste, sur, este y norte. Puede cambiarse con `--area` al enviar las solicitudes. |
| `download.time_step_hours` | Cadencia UTC. El envío exige un paso de 1 h. El conversor lee el paso de su YAML y comprueba que el inicio y el horizonte de la ventana se ajusten a ese paso. |
| `download.pressure_levels` | Niveles de presión en hPa que se solicitan para `pl`. |
| `download.datasets.pl`, `download.datasets.sl` | Identificadores de los conjuntos de presión y superficie del CDS. |
| `download.file_template` | Nombre de cada archivo descargado. Mantenga el patrón `ERA5-AAAAMMDD-AAAAMMDD-pl.grib` o `ERA5-AAAAMMDD-AAAAMMDD-sl.grib` para que el conversor identifique el rango y el producto. |
| `selected_variables` | Mapa de campos para el envío. Cada entrada aporta `source` (`pl` o `sl`) y `cds_name`. La conversión usa los mensajes presentes en los bloques de la ventana y aplica las reglas de remapeo GRIB2. |

El envío recibe el destino con `--output-directory`. Al convertir, proporcione
la carpeta de los GRIB1 con `--input-directory`. El conversor permite elegir
otro YAML con `--model-configuration`. [YAML de ERA5](../../config/models/era5.yaml) ·
[Envío, descarga y conversión de ERA5](era5-grib1.md).

## Longitudes y precisión

| Clave | Uso |
|---|---|
| `standardization.longitude_range` | Convención de longitud del NetCDF. Admite `-180_180` y `0_360`. El recorte de la línea de comandos siempre se expresa en −180° a 180°. |
| `standardization.least_significant_digit` | Mapa opcional por nombre final. Un entero no negativo fija la cuantización. `full` desactiva la cuantización adicional y conserva `float32` y la compresión. Para los campos sin entrada se aplica el valor 2. |

Las configuraciones declaran `spfhprs: full` para conservar la precisión
de la humedad específica en `kg/kg`. En una llamada directa a
`Grib2ToNetCDF`, el mapa se pasa como `least_significant_digits`.
[Contrato NetCDF](../../context/standardize.md#contrato-netcdf).

## Definiciones locales y remapeos

`local_definitions_reserved` declara las disciplinas y los rangos de
categoría y número de parámetro que el conversor identifica como locales.
`remappings` organiza las reglas por centro y por firma
`disciplina-categoría-parámetro`. ERA5 superpone las reglas de `era5` a las
del centro configurado.

| Clave de la regla | Uso |
|---|---|
| `name` | Nombre breve que sustituye al original. La agrupación conserva el sufijo vertical y, cuando corresponde, el estadístico. |
| `units`, `long_name` | Unidades y descripción de la cantidad remapeada. |
| `factor`, `offset` | Transformación `valor_netcdf = valor_grib * factor + offset`. Use 1 y 0 cuando la regla conserva el valor numérico. |

Si una firma local de un centro distinto de NCEP carece de regla, el
conversor advierte y conserva la interpretación de WGRIB2. Compruebe su
significado con las tablas del centro antes de usar el campo.
[Referencia de parámetros GRIB2](grib2-parameter-reference.md) ·
[Procedimiento para incorporar una fuente o un parámetro](grib2-inventory.md#incorporar-una-fuente-o-un-parámetro).
