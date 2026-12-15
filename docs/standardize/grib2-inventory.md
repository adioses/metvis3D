# Lectura e inventario de GRIB2

Use esta referencia para examinar los mensajes de una corrida, interpretar
los campos detectados y revisar qué variables admite el conversor. Para
generar un NetCDF, siga la [guía de estandarización](../standardize.md).

## Mensajes y campos

Un GRIB2 contiene una secuencia de mensajes. Cada mensaje describe un
campo en una grilla, como temperatura a 500 hPa para un tiempo válido.

| Aspecto | Metadatos que lo identifican |
|---|---|
| Origen | Centro, subcentro y versiones de tabla. |
| Cantidad | Disciplina, categoría y número de parámetro. |
| Vertical | Una o dos superficies, con sus tipos y valores. |
| Tiempo | Hora de referencia, plazo, tiempo o intervalo válido, plantilla de producto y procesamiento estadístico. |
| Grilla | Plantilla, dominio, dimensiones y coordenadas. |

La interpretación de los códigos depende de las tablas declaradas y,
para el uso local, del centro originador. Use el nombre breve y las
etiquetas de WGRIB2 junto con los códigos del mensaje.
[Referencia de identidad de parámetros](grib2-parameter-reference.md).

| Sección GRIB2 | Contenido |
|---:|---|
| 0 | Edición GRIB y disciplina. |
| 1 | Centro, subcentro, tablas y hora de referencia. |
| 2 | Uso local opcional, definido por el productor. |
| 3 | Definición de la grilla. |
| 4 | Parámetro, superficies, tiempo y procesamiento estadístico. |
| 5 | Representación de los datos. |
| 6 | Bitmap de disponibilidad de las celdas, cuando existe. |
| 7 | Valores codificados. |
| 8 | Fin del mensaje. |

### Superficies y niveles

| Código | Superficie | Etiqueta frecuente |
|---:|---|---|
| 1 | Superficie terrestre o de agua. | `sfc` |
| 8 | Tope nominal de la atmósfera. | `clm` para una columna delimitada por dos superficies. |
| 100 | Superficie isobárica, codificada en Pa. | `500mb` |
| 101 | Nivel medio del mar. | `msl` |
| 103 | Altura sobre el suelo, en m. | `2 m above ground` |
| 106 | Profundidad bajo la superficie terrestre, en m. | Profundidad de suelo. |
| 151 | Nivel numérico de suelo. | Nivel de suelo. |

Consulte el bloque vertical completo de `-ctl_inv`. Por ejemplo,
`103,2` indica 2 m sobre el suelo, `1` indica una superficie sin valor
escalar y `1,,,8` delimita la columna entre la superficie y el tope
nominal de la atmósfera. El bloque `151,0,1` puede expresar una capa de
suelo mediante dos valores.

El conversor reconoce los niveles isobáricos por el código `100` y
convierte la presión a hPa para el eje `lev`. Un grupo no isobárico con
una sola descripción vertical se escribe sin `lev`. Los grupos que
requieren otro eje vertical, como ciertos grupos de capas de suelo,
quedan fuera del esquema. [Tabla de superficies fijas de NCEP](https://www.nco.ncep.noaa.gov/pmb/docs/grib2/grib2_doc/grib2_table4-5.shtml).

### Procesamiento estadístico

| Código | Etiqueta | Proceso |
|---:|---|---|
| 0 | `ave` | Promedio. |
| 1 | `acc` | Acumulación. |
| 2 | `max` | Máximo. |
| 3 | `min` | Mínimo. |

En `-ctl_inv`, el cuarto componente de una definición como `0,1,193,1`
indica el tipo de procesamiento estadístico. En campos instantáneos
puede faltar y la etiqueta es `none`. El NetCDF registra el proceso en
`statistical_process`, con el valor `instantanea` para los campos
instantáneos. Consulte el GRIB de origen para recuperar los límites del
intervalo. [Tabla de procesamiento estadístico de NCEP](https://www.nco.ncep.noaa.gov/pmb/docs/grib2/grib2_doc/grib2_table4-10.shtml).

## Generar el reporte de una corrida

Desde la raíz del repositorio, con el entorno `metvis3d` activo, ejecute
la [utilidad de inventario](../../scripts/utils/report_grib2_inventory.py).
Sustituya la ruta del ejemplo por la de una única corrida. Ajuste el
patrón a los nombres del modelo, ya que algunos GRIB2 carecen de extensión.

```bash
python scripts/utils/report_grib2_inventory.py \
  "data/raw/ECMWF/YYYYMMDDHH/*.grib2" --center ecmwf --model ifs \
  --output outputs/grib2-analysis/ifs-inventory.md
```

El reporte resume cobertura temporal, grilla, variables admitidas,
grupos con estructuras verticales fuera del esquema y estado de los
remapeos locales. La columna `Variable g2ctl` muestra el nombre de
agrupación previo al remapeo y a la normalización final. El reporte se
genera leyendo cabeceras y usa el mismo muestreo que la conversión.
`--configuration-yml` permite consultar otra configuración GRIB2.

### Inspeccionar un archivo

WGRIB2 ofrece inventarios por mensaje y permite consultar la grilla y el
origen. Cada combinación de opciones determina los campos y el orden de
su salida.

```bash
wgrib2 archivo.grib2 -s
wgrib2 archivo.grib2 -grid
wgrib2 archivo.grib2 -center -subcenter
wgrib2 archivo.grib2 -names ncep -lev -lev0 -varX -ctl_inv
```

`-lev` muestra el nivel legible, `-lev0` su sufijo, `-varX` identifica
el parámetro, centro y tablas, y `-ctl_inv` añade la definición vertical,
el proceso estadístico, la descripción y las unidades. Cuando WGRIB2
presenta `[-]`, se conserva el indicador de cantidad sin unidad física.

PyGRIB permite examinar las coordenadas y la matriz del mismo mensaje.
Los arreglos tienen forma `(ny, nx)`.

```python
import pygrib

with pygrib.open("archivo.grib2") as source:
    message = source.message(1)
    latitude, longitude = message.latlons()
    values = message.values
```

Para una firma de ECMWF, el [inspector de parámetros](../../scripts/utils/inspect_ecmwf_parameter.py)
busca candidatos a `paramId` en las definiciones de ecCodes instaladas.
Confirme la equivalencia con un mensaje real, incluyendo la versión de
tabla local, la plantilla de producto, la definición vertical y el tipo
de procesamiento. [Base de parámetros ECMWF](https://codes.ecmwf.int/grib/param-db/).

## Del inventario al nombre NetCDF

El conversor usa el inventario del primer, segundo y último archivo para
definir las variables. La selección de esos archivos depende de cómo se
distribuyen las variables y los niveles en la corrida.
[Características de los datos y diseño del inventario](grib2-description.md).

La agrupación y los sufijos siguen la convención de `g2ctl` de NCEP. El
nombre breve se obtiene con `-names ncep` de WGRIB2. El conversor agrupa
por firma, nombre breve, sufijo vertical y proceso estadístico, y usa
`prs` para los perfiles isobáricos. Incorpora un sufijo de nivel, como en
`tmp2m`, y agrega el proceso estadístico cuando lo necesita para distinguir
campos. Luego aplica remapeos, pasa los nombres a minúsculas y selecciona
las variables solicitadas. Si persiste una colisión, se detiene.
[Contrato NetCDF](../../context/standardize.md#contrato-netcdf).

### Celdas ausentes

El conversor conserva todas las celdas del mensaje si
`numberOfMissing == 0`. Cuando el mensaje declara celdas ausentes, usa
ecCodes para leer el bitmap original que identifica esas celdas y lo
ordena según la grilla. Así conserva valores válidos cercanos al marcador
`missingValue`. Si se declaran celdas ausentes sin bitmap, la conversión
se detiene. [Sección 6 de GRIB2 en NCEP](https://www.nco.ncep.noaa.gov/pmb/docs/grib2/grib2_doc/grib2_sect6.shtml).

## Incorporar una fuente o un parámetro

1. Conserve el inventario crudo de WGRIB2. Registre los archivos y números
   de mensaje, el centro y subcentro, las tablas maestra y local, la firma,
   la plantilla de producto, la grilla, las superficies y la validez temporal.
2. Confirme que la fuente cumple las condiciones de tiempo, grilla y
   presencia de variables y niveles.
   [Revisión de una fuente o del conversor](grib2-description.md#cambios-de-fuente-o-del-conversor).
3. Consulte las tablas del centro para confirmar el significado, las
   unidades y el intervalo de cada campo local. Vincule la firma con el
   nombre y la transformación confirmados en el YAML.
   [Configuración de remapeos](configuration.md#definiciones-locales-y-remapeos).
4. Compare el NetCDF obtenido con el GRIB de origen. Compruebe el tiempo,
   los niveles, las unidades, la orientación, el recorte, los valores y
   la máscara. Tenga en cuenta la precisión configurada para cada campo.

## Referencias del formato

- [Especificación GRIB2 de NCEP/NOAA](https://www.nco.ncep.noaa.gov/pmb/docs/grib2/grib2_doc/)
- [Sección 1 de GRIB2, identificación](https://www.nco.ncep.noaa.gov/pmb/docs/grib2/grib2_doc/grib2_sect1.shtml)
- [Tabla de centros de NCEP](https://www.nco.ncep.noaa.gov/pmb/docs/on388/table0.html)
