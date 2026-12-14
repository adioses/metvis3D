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
| `--frame-hour HORAS` | Exporta el PNG de un plazo nativo de la selección, expresado como número de horas desde la referencia del NetCDF. El motor captura la secuencia desde el inicio de la ventana hasta el plazo solicitado. |
| `--keep-temporal` | Opcional. Conserva los archivos de trabajo después de una ejecución exitosa. Valor predeterminado `false`. |
| `--reuse-temporal` | Opcional. Reutiliza el `visualization.nc` compatible de la misma identidad. Valor predeterminado `false`. |
| `-h`, `--help` | Muestra las opciones del lanzador. |

Elija exactamente un modo entre `--open`, `--render` y `--frame-hour`. En
ausencia de `timeline`, el modo `--render` incluye todos los tiempos nativos
del archivo. Cuando la receta declara una ventana, el lanzador trabaja con los
plazos comprendidos en ella. [Selección temporal y encuadre](met3D/configuration.md).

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

Las recetas escriben en `outputs-directory` configurado en los yaml. El patrón de
nombre toma la referencia UTC del NetCDF.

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
- [Recetas oficiales](met3D/recipes.md)
