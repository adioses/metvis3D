# Animaciones meteorológicas

Las animaciones convierten un NetCDF estandarizado en fotogramas y videos. Cada
receta YAML selecciona la escena, los plazos, los campos y la composición visual.
El [contrato de animación](../context/animation.md) es común a los motores del
proyecto.

## Met.3D

### Requisitos de entrada y entorno

Use un [NetCDF estandarizado](../context/standardize.md#contrato-netcdf) de una
corrida o ventana. La entrega de entrada debe garantizar tiempos nativos de
paso uniforme, coordenadas y unidades canónicas, y NoData reconocibles. El
lanzador obtiene la identidad de la corrida de los atributos `forecast_date`,
`center` y `model`. Cada receta requiere los campos y niveles de sus actores
activos. [Recetas y sus insumos](met3D/recipes.md).

Active el entorno `metvis3d` de [environment.yml](../environment.yml). El
lanzador usa `Met3D` y, para codificar el video, `ffmpeg` desde `PATH`. El modo
interactivo requiere acceso a una sesión gráfica. Las capturas por lotes
requieren `xvfb-run` con Xvfb, `xauth` y soporte GLX/OpenGL. El proceso debe poder
escribir en `.runtime/` y en el destino configurado. La escena usa recursos
geográficos de la instalación de Met.3D.

### Ejecutar el lanzador

Desde la raíz del proyecto, ejecute el [lanzador común](../scripts/run_met3d_animation.py)
con la receta y el NetCDF. El ejemplo exporta el plazo nativo +6 h.

```sh
conda activate metvis3d
python scripts/run_met3d_animation.py \
  --config config/met3d/animations/jet.yaml \
  --netcdf ruta/corrida.nc \
  --frame-hour 6
```

| Opción | Valores y uso |
| --- | --- |
| `--config` | Obligatoria. Ruta al YAML de animación. |
| `--netcdf` | Obligatoria. Ruta al NetCDF estandarizado. |
| `--open` | Abre la escena para inspección interactiva y espera al cierre de Met.3D. |
| `--render` | Captura un fotograma por tiempo válido seleccionado y genera el MP4. Genera el JPG si la receta habilita `output.thumbnail`. |
| `--frame-hour HORAS` | Exporta el PNG de un plazo nativo de la selección, expresado como número de horas desde la referencia del NetCDF. Con `surface_contours` o `precomputed_streamlines` se captura solo ese plazo. En las demás recetas, la captura empieza al inicio de la ventana. |
| `--keep-temporal` | Opcional. Conserva los archivos de trabajo después de una ejecución exitosa. Valor predeterminado `false`. |
| `--reuse-temporal` | Opcional. Reutiliza el `visualization.nc` compatible de la misma identidad. Valor predeterminado `false`. |
| `-h`, `--help` | Muestra las opciones del lanzador. |

Elija exactamente un modo entre `--open`, `--render` y `--frame-hour`. En
ausencia de `timeline`, el modo `--render` incluye todos los tiempos nativos
del archivo. Cuando la receta declara una ventana, el lanzador trabaja con los
plazos comprendidos en ella. [Selección temporal y encuadre](met3D/configuration.md).

### Caso histórico Ciclón Yaku

Ejecute Yaku manualmente con `run_met3d_animation.py`. Use un NetCDF
estandarizado que incluya los campos y niveles de la receta y apunte
`data_preparation.terrain_file` al DEM del caso. [Insumos y composición](met3D/recipes.md#ciclón-yaku).

Para seleccionar un corte, reste `forecast_date` a cada extremo en UTC y use
las horas resultantes en `timeline.min_forecast_hours` y
`timeline.max_forecast_hours`. Los dos límites son inclusivos. Por ejemplo,
con un NetCDF horario cuya referencia es el **4 de marzo de 2023 a las 00 UTC**,
el YAML versionado selecciona del **6 de marzo a las 00 UTC** al **17 de marzo
a las 23 UTC** (`+48` a `+335 h`). Para ver del **10 de marzo a las 00 UTC** al
**13 de marzo a las 23 UTC** con el mismo archivo, use `+144` a `+239 h`.

`selection.priority_forecast_hour` pertenece al actor `precomputed_streamlines`
y también se mide desde `forecast_date`. La selección de semillas usa ese
plazo, otros tiempos del archivo espaciados por `anchor_interval_hours` y el
último tiempo del archivo. El plazo prioritario debe existir en el NetCDF
de entrada y puede quedar fuera del corte. Al cambiar el archivo, compruebe
los límites de `timeline` y el plazo prioritario con la nueva referencia.

Antes de comparar dos cortes de la misma referencia, use un `output.directory`
distinto para cada uno. El nombre se basa en la referencia del NetCDF y un
render posterior en el mismo destino reemplaza el MP4 y el JPG del corte anterior.

Con el entorno activo, compruebe el plazo `+180 h` con el NetCDF del ejemplo.
Se exporta un solo fotograma, correspondiente al 11 de marzo a las 12 UTC.

```sh
python scripts/run_met3d_animation.py \
  --config config/met3d/animations/yaku.yaml \
  --netcdf data/standardized/ecmwf-era5_20230304_00Z.nc \
  --frame-hour 180
```

Use `--render` en lugar de `--frame-hour 180` para generar el MP4 y el JPG de
todo el corte seleccionado. La receta apunta a `website/video/historical/`.
[Publicación manual en Históricos](website/operation.md#entregar-y-retirar-videos).

### Automatización de Met.3D

El lote inventaría los NetCDF de `netcdf_directory` al iniciar y agrupa las
corridas por `forecast_date` en UTC. Recorre las referencias de la más antigua
a la más reciente y aplica las recetas en el orden de `animations`. Cada
trabajo usa el lanzador común con `--render` y el destino de la receta. Si el
MP4 ya existe, el lote omite su render. Un bloqueo en `.runtime/` permite una
sola ejecución del lote a la vez. [Comando manual](../README.md#automatización-de-met3d).

Para programar el lote en el servidor, instale el bloque de cron del proyecto.
La salida de las ejecuciones programadas se añade a
`outputs/met3d/batch-cron.log`. [Instalación de las tareas de cron](website/operation.md#configurar-el-arranque-automático-con-cron).

El [archivo de configuración del lote](../config/met3d/automation.yaml) es el
predeterminado. Use `--config` para indicar otro YAML. Las rutas que contiene
se resuelven desde la raíz del proyecto.

| Clave | Comportamiento |
| --- | --- |
| `netcdf_directory` | Carpeta de entrada. La configuración del proyecto usa `data/standardized/`. |
| `animations` | Mapa ordenado por nombre de receta. Cada entrada indica el YAML en `config` y los identificadores `centro-modelo` en `models`. Use `enable: false` para excluir una receta. |
| `execution` | `serial` ejecuta todos los trabajos en serie. `parallel` permite ejecutar varios modelos de una misma receta y referencia UTC a la vez. Una receta puede usar `execution: serial` para ejecutarse en serie dentro de un lote paralelo. |
| `max_parallel_models` | El valor global es un entero positivo. Cada receta puede usar su propio entero positivo o `all` para ejecutar todos sus modelos pendientes del grupo. |
| `retention.directory`, `retention.keep_latest` | Carpeta de salida que se limpia y cantidad de videos válidos a conservar por animación, escena, centro, modelo y motor. La configuración del proyecto usa `website/video/recent/` y `3`. |
| `error_log` | Registro de fallos. La configuración del proyecto usa `outputs/met3d/batch-errors.log`. |

La retención se aplica a los productos de las recetas habilitadas cuyo
`output.directory` coincide con `retention.directory` y cuyo nombre usa el
[patrón de entrega a la web](#productos-y-entrega-a-la-web). El lote usa
`ffprobe` desde `PATH` para comprobar que el MP4 contiene video legible. Si la
receta exige miniatura, el JPG también debe estar disponible. Los MP4
ilegibles y las miniaturas faltantes se registran como errores y sus productos
quedan fuera del conteo de videos válidos.

Después de verificar un nuevo producto, el lote conserva los más recientes de
la serie por fecha y hora UTC de referencia y retira cada MP4 excedente junto
con su JPG. Si el render o la comprobación del nuevo producto falla, el lote
conserva los videos anteriores y continúa con los demás trabajos. Cuando la
serie ya tiene la cantidad de videos válidos configurada, las referencias
anteriores al más antiguo de los conservados se omiten aunque su NetCDF siga
disponible. Gestione manualmente los videos de las recetas deshabilitadas.

El lote devuelve un código de salida distinto de cero cuando registra un
fallo. Para un error de render, consulte también el `*.error.log` que deja
el lanzador en el destino de la receta.

### Temporales y ejecución en paralelo

Cada ejecución usa `.runtime/` bajo la raíz del proyecto. La identidad de la
carpeta combina la referencia UTC de la corrida, la animación, la escena, el
centro, el modelo y el motor.

**Ejecute en serie los trabajos con la misma identidad**, incluso si cambian
el modo, el YAML o la carpeta de salida. Una ejecución sin `--reuse-temporal`
reemplaza la carpeta de trabajo anterior de esa identidad. Para ejecutar en
paralelo, use identidades y destinos de archivo distintos.

El NetCDF de origen se abre en modo lectura. Cuando la receta requiere
preparación, el lanzador escribe `visualization.nc` con las variables y máscaras
de visualización. Un render de lectura directa que empieza después del primer
plazo del archivo usa una copia temporal de la ventana, `forecast_window.nc`.
El lanzador también genera la sesión, la configuración de los actores y los
fotogramas que Met.3D necesita.

Para reutilizar una preparación, use `--keep-temporal` en una ejecución y
`--reuse-temporal` en la siguiente. El lanzador comprueba la compatibilidad de
`visualization.nc` y regenera la escena y los fotogramas. Si la preparación
falta o es incompatible, la ejecución se detiene. La lectura directa, incluida
la de Jet, carece de un `visualization.nc` reutilizable. La
[referencia de configuración](met3D/configuration.md#preparación-de-datos)
describe qué se compara.

Yaku también genera un NetCDF de líneas de corriente por tiempo válido en
`streamlines/`. Si `visualization.nc` es compatible, `--reuse-temporal`
reutiliza las líneas cuando coinciden los insumos, los parámetros de cálculo
y todos los plazos solicitados. El lanzador recalcula las líneas si esa
preparación falta o difiere. Al cambiar el corte, ejecute sin
`--reuse-temporal` para generar el `visualization.nc` de la nueva selección.

Tras una ejecución exitosa, el lanzador retira la carpeta de trabajo salvo
que se indique `--keep-temporal`. Si falla, conserva los temporales generados
para diagnóstico. Escribe un `*.error.log` en el destino configurado cuando
puede acceder a él y muestra el error en la terminal. El diagnóstico incluye
la etapa, la configuración, el NetCDF y la salida del comando externo cuando
corresponde.

### Tiempo de captura y memoria

Valores de referencia para Met.3D a **1920 × 1080**.

| Animación | Tiempo medio de captura (s/fotograma) | Crecimiento de RAM (MiB/fotograma) | Máximo estimado de fotogramas en un equipo con 64 GB de RAM |
| --- | ---: | ---: | ---: |
| Jet | 1,06 | 60,9 | 846 |
| Jet DVR | 1,11 | 52,9 | 1006 |
| Anticiclones | 1,43 | 55,9 | 944 |
| Friaje | 1,22 | 86,2 | 599 |
| DANA | 2,47 | 150,2 | 337 |
| DANA DVR | 3,81 | 159,4 | 320 |
| Clouds | 6,98 | 83,3 | 625 |
| Clouds con contornos | 7,01 | 82,4 | 634 |

El máximo se estima para una animación a la vez, con **54 GiB disponibles**
para el render. Se calcula a partir de la RAM de partida y el crecimiento
por fotograma, suponiendo que ese crecimiento se mantiene. La capacidad
real puede variar según los datos y la configuración.

### Productos y entrega a la web

Las recetas escriben en la carpeta indicada por `output.directory`. El patrón
de nombre toma la referencia UTC del NetCDF.

```text
YYYYMMDD_HHZ__animacion__escena__centro-modelo__software.mp4
```

Con `output.thumbnail: true`, el JPG conserva el nombre base del MP4 y se
extrae de su primer fotograma. Una captura individual usa el nombre base y
añade `_frame_YYYYMMDD_HHMMZ.png`, donde la fecha es el tiempo válido en UTC.

Cuando la ejecución vaya a entregar videos a la web, configure
`output.directory` con la ruta de la colección `recent` o `historical` bajo
la raíz de videos del catálogo. El catálogo descubre el MP4 y su JPG del mismo
nombre base. [Configuración del sitio](../website/config/website.yaml).

### Referencias de Met.3D

- [Configuración de escena, animación y preparación](met3D/configuration.md)
- [Tipos de actor, capas y opciones](met3D/actors.md)
- [Recetas de Met.3D](met3D/recipes.md)
