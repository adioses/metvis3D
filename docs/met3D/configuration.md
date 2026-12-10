# Configuración de Met.3D

La escena define el espacio geográfico y su apariencia. La receta reúne los
actores meteorológicos, la cámara, la selección temporal y la salida. Las rutas
relativas de `scene`, `output.directory` y `colourmap_file` parten de la raíz
del proyecto. Las rutas que se pasan como `--config` y `--netcdf` se resuelven
desde el directorio de ejecución.

## Receta

| Clave | Uso | Requisito o valor predeterminado |
| --- | --- | --- |
| `name` | Identificador de la animación. Participa en el nombre de salida y en la identidad de trabajo. | Obligatoria. Letras ASCII, dígitos, guiones o guiones bajos. Para el catálogo, usar minúsculas y separadores simples. |
| `scene` | Ruta al YAML de la escena. | Obligatoria. |
| `domain` | Extensión horizontal de la vista y los actores. | Obligatoria. `scene`, `netcdf` o `intersection`. |
| `timeline` | Ventana de tiempos válidos en horas relativas a la referencia. | Opcional. Al omitirla se usan todos los plazos nativos del NetCDF. |
| `data_preparation` | Selección de variables y máscaras del NetCDF de visualización. | Condicional. Se requiere para las partículas y para aplicar máscaras de visualización. |
| `actors` | Lista ordenada de capas y elementos gráficos. Cada entrada declara su `type`. | Obligatoria. `enabled` es opcional y vale `true` por defecto. Las entradas con `enabled: false` se excluyen de la ejecución. |
| `camera` | Orientación, posición o encuadre, y escala vertical. | Obligatoria. |
| `output` | Rutas de salida, tamaño de la vista y parámetros de codificación. | Obligatoria. |

## Escena

La escena [south_america.yaml](../../config/met3d/scenes/south_america.yaml)
es la referencia de las recetas oficiales. Estas son las opciones de escena.

| Clave | Valores y efecto |
| --- | --- |
| `name` | Identificador, con las mismas reglas que el nombre de animación. |
| `title` | Texto usado por la sesión y los actores de contexto. |
| `area.west`, `area.east` | Longitud en grados, en la convención del NetCDF estandarizado. `west` debe ser menor que `east`. |
| `area.south`, `area.north` | Latitud en grados. `south` debe ser menor que `north`. |
| `view_pressure.bottom_hpa`, `view_pressure.top_hpa` | Límites verticales en hPa. El límite inferior de la escena tiene mayor presión que el superior. |
| `view_pressure.tick_levels_hpa` | Lista de niveles de presión en hPa para las marcas del marco. El actor `volume_frame` puede reemplazarla. |
| `appearance.background_colour`, `appearance.text_colour`, `appearance.frame_colour`, `appearance.label_background_colour` | Colores de fondo, texto, marco y fondo de rótulos. Cada color usa cuatro enteros RGBA de 0 a 255. |
| `basemap.map_file` | Ruta al GeoTIFF del mapa. |
| `basemap.borders_file`, `basemap.coastlines_file` | Rutas a los archivos de fronteras y costas. |
| `basemap.line_colour` | Color RGBA de las líneas del mapa. |
| `basemap.graticule_spacing_degrees`, `basemap.label_spacing_degrees` | Separación entre líneas y entre rótulos de la retícula. Use grados enteros positivos. |

Los campos de escena no tienen valores predeterminados en el lanzador. La
escena oficial resuelve sus recursos con `$MET3D_BASE`. Si esa variable no está
definida, el lanzador busca `share/met3d` en el prefijo del ejecutable `Met3D`
encontrado en `PATH`.

Para el relleno por bandas sobre el relieve, el lanzador adapta una copia del
shader de topografía de Met.3D. `MET3D_HOME` puede indicar el directorio de
recursos de una instalación compatible. Si se omite, usa `share/met3d` del
prefijo de `Met3D`. La copia se guarda en la carpeta de trabajo de la ejecución.

## Dominio y cámara

| Valor de `domain` | Extensión horizontal |
| --- | --- |
| `scene` | Los límites del mapa `area` de la escena. |
| `netcdf` | Los extremos de `latitude` y `longitude` del NetCDF. |
| `intersection` | El rectángulo común entre ambos. Debe tener ancho y alto positivos. |

El dominio define las cajas de dibujo y deja intacta la malla del NetCDF. Los
límites verticales de la escena proceden de `view_pressure`. Los volúmenes
definen su propio intervalo dentro de esos límites.

| Clave de `camera` | Valores y cuándo se usa |
| --- | --- |
| `framing` | Obligatoria. `fixed` conserva la posición y los ejes del YAML. `adaptive` calcula una posición a partir del dominio, el volumen de presión, la orientación y la proporción de salida. |
| `vertical_scaling` | Obligatoria en ambos modos. Factor positivo de escala vertical. |
| `y_axis`, `z_axis` | Obligatorios en ambos modos. Cada vector tiene `longitude`, `latitude` y `world_z`. Los vectores representan la orientación y deben ser no nulos y no paralelos. |
| `origin` | Obligatorio con `fixed`. Tiene `longitude` y `latitude` en grados, y `world_z` en las coordenadas de la escena. Con `adaptive` el programa calcula el origen. |
| `viewport_fraction` | **Obligatoria con `adaptive`**, sin valor predeterminado. Para encuadrar la escena en la vista, use una fracción positiva hasta `1`. Valores menores dejan más margen. Con `fixed` se ignora. |

Este encuadre adaptable usa una fracción de vista de `0.86`.

```yaml
domain: intersection
camera:
  framing: adaptive
  viewport_fraction: 0.86
  vertical_scaling: 36
  y_axis: {longitude: 0.0, latitude: 0.6, world_z: 0.8}
  z_axis: {longitude: 0.0, latitude: 0.8, world_z: -0.6}
```

## Plazos nativos

Si se declara `timeline`, ambas claves son obligatorias.

| Clave | Valores y efecto |
| --- | --- |
| `timeline.min_forecast_hours` | Número de horas desde `forecast_date`. Límite inferior inclusivo. |
| `timeline.max_forecast_hours` | Número de horas desde `forecast_date`. Límite superior inclusivo, igual o mayor que el mínimo. |

La ventana debe contener al menos un plazo nativo. El paso se obtiene del
NetCDF y la selección debe ser uniforme. `--frame-hour` tiene que coincidir
con un tiempo válido de esa selección. La cadencia del pronóstico y
`output.frames_per_second` son parámetros independientes.

## Preparación de datos

| Clave | Valores y cuándo se usa |
| --- | --- |
| `data_preparation.surface_pressure` | Nombre del campo de presión superficial, normalmente `pressfc`. Se declara con el bloque y admite `null` cuando ninguna variable requiere máscara bajo superficie. Cuando se aplica esa máscara, el campo debe estar entre las variables a preparar, tener dimensiones de superficie y unidades `Pa`. |
| `data_preparation.variables` | Mapa por nombre de variable del NetCDF estandarizado. La preparación debe resolver al menos una variable. |
| `variables.<campo>.units` | Obligatoria por variable declarada. Cadena que debe coincidir con las unidades del NetCDF. |
| `variables.<campo>.mask_below_surface` | Booleano obligatorio por variable declarada. `true` marca como ausentes las celdas isobáricas cuya presión supera la presión superficial y las columnas cuya presión superficial está ausente. `false` usa la máscara nativa sin añadir esa condición. Los campos de superficie solo admiten `false`. |
| `variables.<campo>.pressure.bottom_hpa`, `variables.<campo>.pressure.top_hpa` | Máscara vertical opcional para un campo isobárico. Ambos límites son obligatorios al declarar `pressure` y deben cumplir `0 < top_hpa < bottom_hpa`. Se conservan las coordenadas de presión y se marcan como ausentes los valores fuera del intervalo inclusivo. |

El NetCDF de visualización conserva las coordenadas nativas y prepara solo
los campos que corresponden. El sombreado de superficie incorpora su presión
superficial y su campo de color cuando se prepara un NetCDF. Los actores por
bandas incorporan el campo representado y, si procede, su topografía. Las
partículas incorporan sus tres componentes de viento y requieren máscara bajo
superficie. Un `interpolation_center` en un actor por bandas también genera un
campo temporal centrado, incluso sin `data_preparation` explícito.

Si la receta usa lectura directa y la ventana de captura comienza después del
primer tiempo del archivo, el lanzador prepara `forecast_window.nc`. Esta
copia conserva los campos, los valores NoData y la malla para los plazos de la
ventana. `--reuse-temporal` se aplica a `visualization.nc`. Comprueba el origen
mediante ruta, tamaño, fecha de modificación e identidad de la corrida, y
comprueba la configuración de preparación, los campos, las coordenadas y la
declaración de NoData del temporal.

## Salida

| Clave de `output` | Valores y requisito |
| --- | --- |
| `directory` | Obligatoria. Carpeta de entrega. Las recetas oficiales apuntan a `outputs/tmp_reimplentation`. |
| `filename` | Obligatoria. Patrón que debe producir un nombre simple terminado en `.mp4`. Acepta `{reference}`, `{animation}`, `{scene}`, `{center}`, `{model}` y `{software}`. `software` vale `met3d`. |
| `width_px`, `height_px` | Ancho y alto de captura en píxeles. Enteros positivos obligatorios. |
| `frames_per_second` | Tasa positiva de reproducción. Obligatoria para renderizar el video. |
| `video_codec`, `pixel_format` | Nombres que admite FFmpeg para el MP4, como `libx264` y `yuv420p`. Obligatorios para renderizar el video. |
| `thumbnail` | `true` genera el JPG del primer fotograma con el mismo nombre base. Valor predeterminado `false`. |

Este patrón de `filename` genera nombres compatibles con el catálogo web.

```yaml
filename: "{reference:%Y%m%d_%H}Z__{animation}__{scene}__{center}-{model}__{software}.mp4"
```

[Guía de ejecución](../animations.md) · [Opciones de actores](actors.md) ·
[Recetas oficiales](recipes.md)
