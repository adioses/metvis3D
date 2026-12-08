# Estandarización de datos meteorológicos

La librería prepara un NetCDF común a partir de archivos de pronóstico GRIB2
o pares diarios de reanálisis ERA5 en GRIB1. Se puede ejecutar como un
proceso independiente y entregar sus archivos a distintos consumidores.

## Entradas y tiempos

- **Pronóstico GRIB2.** Cada conversión reúne al menos tres archivos de una
  corrida, con una hora de inicialización y una grilla comunes y un archivo
  por tiempo válido. El lanzador construye la lista de archivos esperados
  a partir de la fecha, el ciclo y el horizonte inclusivo en el YAML de
  cada modelo. Detiene la ejecución si falta un archivo previsto.
  [Guía práctica GRIB2](../docs/grib2-guia-practica.md).
- **Reanálisis ERA5.** Los pares diarios de presión y superficie se
  traducen a GRIB2 y se agrupan por tiempo válido para reutilizar el
  escritor. El origen de `time` es el inicio UTC de la ventana.
  [Guía de ERA5](../docs/era5-grib1.md).
- **Cadencia para animación.** La librería admite intervalos variables y
  conserva los tiempos válidos. Para producir videos se elige una ventana
  con un paso constante desde la conversión. Un ejemplo probado es IFS
  del 3 de septiembre de 2026 a las 00 UTC, de +0 a +120 h cada 3 h.
  El tramo posterior a +144 h del YAML de IFS queda fuera de esta
  comprobación. [Configuración IFS](../config/models/ifs.yaml).

## Contrato NetCDF

| Aspecto | Regla |
|---|---|
| Archivo | Un NetCDF por corrida o ventana, con nombre `{center}-{model}_{YYYYmmdd}_{HH}Z.nc`. El nombre identifica la inicialización del pronóstico o el inicio del reanálisis. El conversor rechaza una salida existente. |
| Coordenadas | `time` expresa horas desde la referencia. Si hay campos isobáricos, `lev` conserva los niveles del GRIB ordenados de mayor a menor presión, con unidades `millibars` y `positive=down`. `latitude` y `longitude` son ejes geográficos en grados. El archivo declara `Conventions=CF-1.10`. |
| Dimensiones | Los campos isobáricos usan `(time, lev, latitude, longitude)`. Los campos con una sola descripción vertical fuera del eje isobárico usan `(time, latitude, longitude)`. |
| Grilla | El conversor conserva los puntos de la grilla geográfica rectangular. El recorte opcional usa `(oeste, sur, este, norte)` en −180° a 180°, dentro del dominio y sin cruzar el antimeridiano. Las columnas se ordenan junto con sus coordenadas según la convención de longitud. |
| Valores y precisión | Los campos se escriben como `float32` con compresión `zlib` y cuantización `least_significant_digit=2` por defecto. El YAML admite excepciones por variable. `spfhprs: full` conserva la humedad específica en `kg/kg` sin cuantización adicional. |
| Selección y remapeos | La selección usa los nombres finales del NetCDF. Los remapeos YAML fijan el nombre, la descripción y las unidades, y aplican un factor y un desplazamiento cuando corresponde. Se conservan la firma, la información de tablas, la superficie y el tipo de proceso estadístico. |
| No data | Se utiliza [bitmap de GRIB2](#celdas-ausentes) para determinar los no datos desde la fuente inicial. |

Los YAML de los modelos determinan las rutas, los plazos o la cadencia y
la selección de campos. Las equivalencias entre parámetros se registran
en las definiciones GRIB2. [Configuraciones de modelos](../config/models) y
[definiciones GRIB2](../config/grib2-definitions.yaml).

### Celdas ausentes

La sección 6 del formato GRIB2 define el *bitmap*. Este mapa
indica, para cada punto de la grilla, si el mensaje contiene un dato o si el
dato está ausente.
[Especificación GRIB2, sección 6](https://www.nco.ncep.noaa.gov/pmb/docs/grib2/grib2_doc/grib2_sect6.shtml).

El conversor usa el bitmap del mensaje original porque, en los casos observados,
PyGRIB puede marcar por error como ausentes algunos valores meteorológicos
debido a un Bug de la libreria

## Pruebas manuales de pronóstico

Se ejecutó una conversión corta por modelo en el entorno `metvis3d`, con
tres plazos por corrida y un recorte común. En las cuatro salidas se
comprobaron los tiempos, la presencia de todas las variables configuradas,
el orden de los niveles y las longitudes, las dimensiones de `tmp2m` y
`tmpprs` y la precisión de `spfhprs`.

| Modelo | Corrida UTC | Plazos probados (h) | Variables | Niveles |
|---|---|---|---:|---:|
| [IFS](../config/models/ifs.yaml) | 2026-09-03 00Z | 0, 3, 6 | 14 | 13 |
| [GFS](../config/models/gfs.yaml) | 2026-08-16 00Z | 0, 3, 6 | 14 | 26 |
| [WRF](../config/models/wrf.yaml) | 2026-06-20 00Z | 0, 6, 12 | 13 | 16 |
| [ETA](../config/models/eta.yaml) | 2026-06-20 00Z | 0, 6, 12 | 13 | 17 |

Para reproducir las pruebas, abra una terminal en la raíz del repositorio
con el entorno `metvis3d` activo. Use el modelo, la fecha y el último
plazo de la tabla. El ejemplo corresponde a IFS.

~~~bash
python scripts/convert_grib2_to_netcdf.py \
  --model ifs --date 20260903 --cycle-hour 00 --forecast-hours 6 \
  --area -79 -11 -75 -8 --output-directory outputs/validacion/estandarizacion

ncdump -h \
  outputs/validacion/estandarizacion/ecmwf-ifs_20260903_00Z.nc
~~~

Estas pruebas verifican la estructura y la selección de campos de cada
salida. Para la comparación científica con los originales, contraste los
tiempos, niveles, unidades, máscaras y valores, con tolerancias según la
precisión aplicada. Para ERA5, el ejemplo reproducible cruza medianoche.
[Comprobación de ERA5](../docs/era5-grib1.md#prueba-con-los-datos-disponibles).
