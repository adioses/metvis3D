# Guía de estandarización

Use esta guía para convertir una corrida de pronóstico GRIB2 o una ventana
de reanálisis ERA5 a NetCDF. Las dos rutas producen archivos con el mismo
[contrato NetCDF](../context/standardize.md#contrato-netcdf).

## Entorno y datos

Desde la raíz del repositorio, active el entorno `metvis3d` definido en
[environment.yml](../environment.yml). La conversión usa WGRIB2 para
inventariar mensajes, PyGRIB para leer coordenadas y matrices, ecCodes para
leer el bitmap de GRIB2 y preparar los GRIB de ERA5, y NetCDF4 para escribir
la salida.

```bash
conda activate metvis3d
```

Para pronóstico, ubique los GRIB2 según las rutas y plantillas del modelo.
Para ERA5, indique la carpeta que contiene los bloques GRIB1 descargados.
[Configuración de modelos](standardize/configuration.md).

## Convertir una corrida GRIB2

El [lanzador de pronóstico](../scripts/convert_grib2_to_netcdf.py) tiene
configuraciones para `gfs`, `ifs`, `eta` y `wrf`. Indique la fecha de
inicialización en formato `YYYYMMDD`, el ciclo UTC con dos dígitos y el
último plazo en horas. El plazo debe estar en el calendario del modelo y
abarcar al menos tres archivos. Para IFS, el siguiente comando solicita
los plazos 0, 3 y 6 h. Sustituya `YYYYMMDD` por la fecha de la corrida.

```bash
python scripts/convert_grib2_to_netcdf.py \
  --model ifs --date YYYYMMDD --cycle-hour 00 --forecast-hours 6
```

El lanzador exige todos los archivos esperados hasta el plazo inclusive.
`--dia`, `--hh` y `--horas` son alias de `--date`, `--cycle-hour` y
`--forecast-hours`, respectivamente.
[Características de los datos GRIB2](standardize/grib2-description.md).

## Obtener y convertir datos ERA5

1. Envíe las solicitudes de presión y superficie al Climate Data Store. El
   envío guarda los identificadores en `solicitudes.json`.
   [Script de envío](../scripts/submit_era5.py).
2. Pase ese registro a `--requests` para recuperar los bloques disponibles.
   [Script de descarga](../scripts/download_era5.py).
3. Indique la carpeta descargada con `--input-directory`. El conversor
   procesa la carpeta completa si se omiten las opciones de ventana.
   [Conversor ERA5](../scripts/convert_grib1_to_netcdf.py).

Este ejemplo convierte todos los bloques de la carpeta indicada.

```bash
python scripts/convert_grib1_to_netcdf.py \
  --input-directory data/raw/ERA5/ejemplo
```

Para convertir solo una parte de la carpeta, use juntos `--date`,
`--init-hour` y `--forecast-hours`. El horizonte es inclusivo y debe
ajustarse a la cadencia del YAML. [Envío, descarga y conversión de ERA5](standardize/era5-grib1.md).

## Opciones comunes

| Opción | Uso |
|---|---|
| `--area OESTE SUR ESTE NORTE` | Recorta la grilla a un rectángulo en grados. Las longitudes se indican en −180° a 180° y las latitudes en −90° a 90°. El rectángulo debe quedar dentro del dominio y contener puntos de la grilla, sin cruzar el antimeridiano. Al omitir la opción se conserva el dominio completo. |
| `--definitions-configuration RUTA` | Indica el YAML de definiciones y remapeos GRIB2. El predeterminado es `config/grib2-definitions.yaml`. |
| `--output-directory RUTA` | Especifica la carpeta de salida. El destino predeterminado es `data/standardized/` en el repositorio. Para ERA5 el destino debe quedar fuera de `data/raw/` y de su carpeta de origen. |
| `--help` | Muestra las opciones del lanzador. |

## Consultar la salida

La conversión produce un archivo `{center}-{model}_{YYYYMMDD}_{HH}Z.nc` y
rechaza un destino que ya exista. En pronóstico, una escritura interrumpida
puede dejar un archivo incompleto en el destino. En ERA5, el lanzador coloca
el archivo en el destino después de terminar la escritura.

Use `ncdump` para consultar los atributos, dimensiones, variables y valores
del eje temporal. Sustituya la ruta de ejemplo por la del archivo generado.

```bash
ncdump -h ruta/al/archivo.nc
ncdump -v time ruta/al/archivo.nc
```

Si el conversor de pronóstico avisa que faltan variables seleccionadas,
revise la cobertura antes de usar el archivo. Para animar, confirme el paso
uniforme y la disponibilidad de los campos, niveles y unidades de la receta.
[Guía de animaciones](animations.md).

## Referencias técnicas

- [Configuración de modelos y remapeos](standardize/configuration.md)
- [Características de los datos GRIB2 y diseño del inventario](standardize/grib2-description.md)
- [Lectura e inventario de GRIB2](standardize/grib2-inventory.md)
- [Referencia de parámetros GRIB2](standardize/grib2-parameter-reference.md)
- [Flujo ERA5 desde el CDS hasta NetCDF](standardize/era5-grib1.md)
