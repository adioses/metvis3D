# Actores de Met.3D

Cada entrada de `actors` requiere `type`. La opción `enabled` admite `true`
y `false` y vale `true` por defecto. Los tipos disponibles son: 
- `basemap`
- `volume_frame`
- `valid_time`
- `surface_topography`
- `filled_contours`
- `surface_filled_contours`
- `horizontal_section`
- `isosurface`
- `volume`
- `wind_particles` 

Dentro de `horizontal_section`, `layers` tiene su propia
lista de tipos. El lanzador genera las barras de color y los rótulos de
acumulación a partir de las opciones de los actores.

Las tablas indican los valores predeterminados cuando existen. Una clave
marcada como obligatoria debe declararse al usar el tipo o la modalidad que
la consume.

## Convenciones gráficas y de datos

- Las presiones configuradas se expresan en hPa. Los campos isobáricos usan
  `(time, lev, latitude, longitude)` y los de superficie usan
  `(time, latitude, longitude)`. La coordenada `lev` del NetCDF estandarizado
  utiliza `millibars` y se ordena de mayor a menor presión.
- Los colores RGBA tienen cuatro enteros de 0 a 255. `colour_rgb` usa tres
  enteros de 0 a 255. Las opacidades de transferencia usan números de 0 a 1,
  donde `0` es transparente.
- Las posiciones de pantalla `position` y `legend_position` se expresan en
  coordenadas normalizadas entre `-1` y `1`. `x` crece hacia la derecha y `y`
  hacia arriba. Un rectángulo de leyenda tiene `x`, `y`, `width` y `height`.
  Debe cumplir `−1 ≤ x < x + width ≤ 1` y `−1 ≤ y − height < y ≤ 1`.

## Mapa, marco y hora válida

| Tipo | Opciones propias |
| --- | --- |
| `basemap` | Usa los recursos, colores y espaciados del bloque `basemap` de la escena. |
| `volume_frame` | `tick_levels_hpa` admite una lista de presiones en hPa. Si se omite, usa `scene.view_pressure.tick_levels_hpa`. |
| `valid_time` | El texto muestra el modelo y la hora válida sincronizada con la escena. Sus opciones están en la tabla siguiente. |

| Opción de `valid_time` | Valores y efecto |
| --- | --- |
| `text_prefix`, `text_suffix` | Textos obligatorios que preceden y siguen a la hora válida. |
| `font`, `font_size` | Familia tipográfica y tamaño del rótulo. Obligatorios. |
| `position.x`, `position.y` | Ubicación obligatoria del rótulo en coordenadas de pantalla. |
| `font_colour`, `background_colour` | Colores RGBA obligatorios del texto y su fondo. |

## `surface_topography`

Representa el relieve mediante la presión superficial. `field` es el nombre
obligatorio de ese campo. `geographic_lines` admite un color RGBA y activa
costas y fronteras sobre el relieve. Su valor predeterminado es `null`.

`shading` es opcional y añade un campo de superficie como pseudocolor
continuo. La geometría usa presión en `Pa` o `hPa`. El campo de color debe
estar en la misma malla de superficie.

| Clave de `shading` | Valores y requisito |
| --- | --- |
| `field` | Nombre obligatorio del campo usado para colorear. |
| `units` | Opcional. Si se declara, debe coincidir con el atributo `units` del campo. |
| `statistical_process` | Opcional. Si se declara, debe coincidir con el atributo homónimo del campo. |
| `minimum`, `maximum` | Límites finitos obligatorios en unidades nativas, con `minimum < maximum`. La transferencia prolonga el color de sus extremos fuera del intervalo. |
| `opacity` | Obligatoria. Número de 0 a 1. |
| `transparent_zero` | Solo admite `false`, que es el valor predeterminado. El cero es un valor del campo. Las celdas ausentes se identifican mediante NoData. |
| `colourmap` o parámetros HCL | Configure una paleta predefinida o una rampa HCL según la [referencia de transferencias](#transferencias-continuas-y-leyendas). |
| `colour_steps`, `colourbar_name`, `label`, `legend_position` | Obligatorios. `colour_steps` es un entero desde `2`. El nombre identifica la transferencia y `label` rotula la leyenda. |
| `label_size`, `tick_labels`, `tick_marks`, `reverse_colourmap` | Opcionales. Valores predeterminados `24`, `6`, `11` y `false`, respectivamente. |
| `accumulation` | Opcional. Para lluvia admite `since_forecast_initialization` y exige `statistical_process: acc` en el NetCDF y un `minimum` no negativo. Añade el rótulo del período acumulado. |
| `note.position`, `note.font`, `note.font_size` | Obligatorias cuando se declara `accumulation`. Configuran la posición y tipografía del rótulo generado. |

## `filled_contours` y `surface_filled_contours`

Ambos tipos representan un campo de superficie con colores discretos.
`filled_contours` lo dibuja en el plano gráfico `display_pressure_hpa`, que
debe estar dentro de la escena. `surface_filled_contours` lo proyecta sobre
`topography_field`, un campo obligatorio de presión superficial en `Pa` o
`hPa` de la misma malla. `geographic_lines` es opcional y funciona sobre el
relieve como en `surface_topography`.

| Clave | Valores y requisito |
| --- | --- |
| `name` | Nombre obligatorio y único entre los actores por bandas de la receta. Identifica las transferencias y su leyenda. |
| `field.name` o `field.by_model` | Declare uno. `name` identifica el campo de superficie. `by_model` es un mapa de `centro-modelo` en minúsculas a nombre de campo. Debe incluir una entrada para el modelo del NetCDF. |
| `field.units` | Obligatoria. Debe coincidir con las unidades nativas. |
| `field.statistical_process` | Opcional. Si se declara, debe coincidir con el atributo homónimo del campo. |
| `colourmap_file` | Ruta obligatoria al YAML de bandas, relativa a la raíz del proyecto o absoluta. |
| `value_scale` | Factor positivo y finito para expresar valores nativos en unidades de la paleta. Predeterminado `1`. Debe declararse cuando las etiquetas de unidades difieren. Por ejemplo, `0.01` convierte Pa en hPa. |
| `interpolation_center` | Número finito opcional, en unidades nativas. Genera un campo temporal desplazado y ajusta los cortes para representar con precisión los límites de las bandas. Al omitirlo, se usa el campo nativo. |
| `lines.width`, `lines.colour` | El bloque `lines` es opcional. Al declararlo, defina un ancho positivo y un color RGBA. Las líneas siguen los límites internos de la paleta y requieren al menos dos bandas. |
| `legend` | Bloque obligatorio con las opciones de la tabla siguiente. |
| `accumulation_note` | Rótulo opcional para una capa de precipitación acumulada. Requiere `position.x`, `position.y`, `font` y `font_size`. |

| Clave de `legend` | Valores y requisito |
| --- | --- |
| `title` | Opcional. Por defecto combina el nombre del actor y las unidades de la paleta. |
| `position.x`, `position.y`, `position.width`, `position.height` | Obligatorias. Posición y tamaño de la primera muestra de color. |
| `row_spacing` | Separación vertical obligatoria. Debe ser al menos igual a `position.height` y dejar el título y las muestras dentro de la vista. |
| `label_spacing` | Separación horizontal obligatoria entre muestra y rótulo, en coordenadas de pantalla. |
| `font`, `font_size` | Familia y tamaño de letra obligatorios. |
| `high_values_at_top` | Booleano opcional, predeterminado `false`. `true` coloca los valores altos arriba. |
| `tick_values` | Lista opcional de límites inferiores de las bandas que se rotulan. Cuando se omite, el programa escribe el rótulo de cada banda. |

### Paleta de bandas

El YAML de paleta requiere `units` con texto no vacío, `intervals` con el valor
`left_closed_right_open` y `bands` con una lista no vacía. Cada banda usa
`lower`, `upper`, `hex` y `opacity`. Incluye el límite inferior y excluye el
superior. Los límites finitos deben ser crecientes y contiguos. `lower: null`
abre el extremo inferior de la primera banda y `upper: null` abre el extremo
superior de la última. Cada banda debe tener al menos un límite finito.

`hex` usa `#RRGGBB` entre comillas. `opacity` va de `0` a `1`. Una banda con
opacidad `0` deja visible el fondo. [Paletas del proyecto](../../assets/colormaps).

```yaml
units: mm
intervals: left_closed_right_open
bands:
  - {lower: null, upper: 1, hex: '#FFFFFF', opacity: 0}
  - {lower: 1, upper: 25, hex: '#78B8FA', opacity: 0.6}
  - {lower: 25, upper: null, hex: '#E01300', opacity: 0.6}
```

## `horizontal_section`

El actor requiere `name` único, `pressure_hpa` positivo, `level_selection` y
una lista no vacía `layers`. `level_selection` admite `exact` y
`nearest_native`. `exact` requiere el nivel indicado. `nearest_native` busca
el nivel existente más próximo y, en empate, elige el de mayor presión. El
nivel efectivo debe pertenecer al volumen de la escena.

### Capas

| `layers[].type` | Opciones |
| --- | --- |
| `wind_barbs` | Se admite una capa por sección. Requiere las opciones de viento de la tabla siguiente. |
| `line_contours` | Requiere `field`, `minimum`, `maximum`, `value_scale`, `interval`, `line_width` y `colour`. `interval` es positivo. Los valores y el intervalo se dividen por `value_scale` antes de pasar a las unidades nativas. |
| `filled_contours` | Requiere `field`, `minimum`, `maximum`, `value_scale`, `label`, `colour_steps`, `extend_below_min`, `extend_above_max`, `legend_position` y los parámetros de una transferencia continua. `name` es opcional y permite que un DVR haga referencia a la capa. `label_size`, `tick_labels`, `tick_marks` y `reverse_colourmap` son opcionales. |

Para las dos capas de contornos, `minimum < maximum` y `value_scale > 0`.
`units` es obligatoria para un `field` directo y debe coincidir con la unidad
del NetCDF. Para un campo derivado es obligatoria si un DVR usa la capa como
referencia de color. `extend_below_min` y `extend_above_max` son booleanos que
prolongan el color de los extremos cuando se habilitan. El plano debe tener
datos utilizables de los campos requeridos en cada plazo seleccionado.

| Opción de `wind_barbs` | Valores y efecto |
| --- | --- |
| `wind_u`, `wind_v` | Nombres obligatorios de las componentes isobáricas del viento. Ambas deben estar en `m/s` y tener celdas válidas en común. |
| `spacing_degrees` | Separación entre barbas en grados. Obligatoria. |
| `min_length_degrees`, `max_length_degrees` | Longitudes mínima y máxima en grados. Obligatorias. |
| `line_width`, `colour` | Grosor de línea y color RGBA. Obligatorios. |

## Campos directos y derivados de presión

En una sección o volumen, `field.name` identifica un campo isobárico. Para
un campo derivado, declare también `field.derived_from` como un mapa de roles
de entrada de Met.3D a nombres de variables del NetCDF. El cálculo lo realiza
Met.3D. Cada rol mantiene una sola asignación de variable en la escena.

| `field.name` de las recetas oficiales | Roles de `derived_from` |
| --- | --- |
| `wind_speed` | `eastward_wind`, `northward_wind` |
| `potential_vorticity_baroclinic_metpy` | `eastward_wind`, `northward_wind`, `air_temperature` |
| `equivalent_potential_temperature` | `air_temperature`, `specific_humidity` |

El inventario de campos derivados de la instalación de Met.3D determina qué
otros nombres y roles están disponibles.

## `isosurface` y `volume`

Los volúmenes requieren `name`, `pressure.bottom_hpa`, `pressure.top_hpa` y
`style.ray_step_size`, el paso de muestreo del volumen. El intervalo debe
estar dentro de la escena y del rango disponible en `lev`, con mayor presión
en `bottom_hpa` que en `top_hpa`.

`type: isosurface` selecciona una isosuperficie. `type: volume` requiere
`render_mode`, que admite `isosurface` o `dvr`.

### Isosuperficie

| Clave | Valores y requisito |
| --- | --- |
| `field` | Un campo isobárico directo o derivado. Obligatorio. |
| `isovalue` | Valor obligatorio de la superficie en la escala declarada. |
| `isovalue_step` | Incremento del control interactivo. Valor predeterminado `1`. |
| `value_scale` | Factor para expresar el umbral en otras unidades. Valor predeterminado `1`. El umbral y el incremento se dividen por este factor para llegar a las unidades nativas. |
| `style.colour` | Color RGBA obligatorio de la superficie. |

### DVR

El paso de rayo debe ser finito y positivo. Para un solo campo puede definir
`field` y su transferencia en `style`. Como alternativa, `fields` admite una
lista ordenada de una o dos entradas `{field, style}`. Si se declara
`fields`, `field` se omite en el actor, y `style.ray_step_size` sigue siendo
un parámetro común. Cada campo debe tener una transferencia con nombre
distinto.

| Clave del `style` de cada campo | Valores y requisito |
| --- | --- |
| `threshold` | Obligatorio. Umbral finito. En la modalidad directa usa las unidades nativas. Con `colour_reference` usa las unidades de la sección referenciada. |
| `visible` | Obligatorio en la modalidad directa. `above` muestra valores por encima del umbral y requiere `maximum`. `below` muestra valores por debajo y requiere `minimum`. |
| `minimum`, `maximum` | Límites finitos. Para `below`, `minimum` queda por debajo del umbral. Para `above`, `maximum` queda por encima. El color del extremo exterior se prolonga en el lado visible. |
| `colourmap` o parámetros HCL | Configuran la transferencia directa de color con opacidad constante. Véase la [referencia de transferencias](#transferencias-continuas-y-leyendas). |
| `colour_rgb` | Color RGB constante con rampa creciente de opacidad. Requiere `visible: above`. El alfa es cero en `threshold` y alcanza `opacity` en `maximum`. |
| `colour_reference.section`, `colour_reference.layer` | Modalidad alternativa a la transferencia directa. Ambas claves son obligatorias al declarar `colour_reference`. Identifican una capa `filled_contours` de una sección activa con el mismo `field` y una rampa HCL. Usa su escala y la recorta hasta el `threshold` inclusivo. El umbral debe superar el mínimo de la sección y quedar dentro de su rango. |
| `opacity`, `colour_steps`, `legend_position` | Obligatorias en ambas modalidades. Opacidad de 0 a 1, al menos dos pasos enteros de color y rectángulo de la leyenda. |
| `colourbar_name`, `label` | Obligatorios en la modalidad directa. Con `colour_reference`, el lanzador genera el nombre y el rótulo. |
| `label_size`, `tick_labels`, `tick_marks`, `reverse_colourmap` | Opcionales en la modalidad directa. Predeterminados `24`, `6`, `11` y `false`. La referencia de color fija tres rótulos y tres marcas y hereda el tamaño y la orientación de la capa. |

Con opacidad constante, el valor exacto del umbral queda fuera de la zona
visible. La transferencia referenciada incluye su umbral máximo. La rampa
RGB tiene alfa cero en su umbral.

## Transferencias continuas y leyendas

La misma plantilla de leyenda sirve para el pseudocolor de superficie, el
relleno de secciones y el DVR. Las opciones de color dependen del actor.

| Forma | Claves y valores |
| --- | --- |
| Paleta predefinida | `colourmap` con un nombre de la instalación de Met.3D. Consulte el [catálogo visual](#paletas-predefinidas) o la lista **Predefined** en el editor de la función de transferencia de color. `opacity` es obligatoria en esta modalidad. |
| Rampa HCL | Declare `hue`, `chroma`, `dark_luminance` y `light_luminance`. `hue` es un ángulo en grados y la luminancia se expresa en la escala HCL de 0 a 100. El rango de croma lo determina el editor nativo. Es la forma usada cuando se omiten la paleta predefinida y la rampa RGB. En una sección, `opacity` es opcional en esta forma y vale `1` de manera predeterminada. |
| Rampa RGB | `colour_rgb`, disponible en el DVR directo con `visible: above`. El color se mantiene fijo y varía la opacidad. |
| Referencia a una sección | `colour_reference`, disponible en el DVR. Se vincula a una capa de relleno con el mismo campo. |

`label` indica el texto de la barra de color. `label_size`, `tick_labels` y
`tick_marks` fijan el tamaño y el número de rótulos y marcas. Sus valores
predeterminados son `24`, `6` y `11`, respectivamente. `reverse_colourmap`
admite `true` y `false` e invierte la orientación de la escala. Su valor
predeterminado es `false`. `colour_steps` es el número entero de pasos de
color. Los colores de fondo y texto de la leyenda proceden de `appearance`
en la escena.

### Paletas predefinidas

La lámina muestra las 50 paletas que carga Met.3D 2.0.0b11, incluidas las de
Scientific Colour Maps 7. Use el nombre exacto de la rampa en `colourmap`.

![Paletas predefinidas de Met.3D. Cada rampa va de valores bajos a altos.](images/paletas-predefinidas.png)

## `wind_particles`

Calcula rastros de viento desde puntos de siembra que se reconstruyen en cada
plazo. Requiere `data_preparation` con presión superficial en Pa. Los campos
del actor se incorporan con máscara bajo superficie.

| Clave | Valores y requisito |
| --- | --- |
| `wind_u`, `wind_v`, `wind_omega` | Nombres obligatorios de variables isobáricas. Unidades `m/s`, `m/s` y `Pa/s`, respectivamente. |
| `pressure.bottom_hpa`, `pressure.top_hpa` | Intervalo vertical obligatorio dentro de la escena. `bottom_hpa` debe ser mayor que `top_hpa`. |
| `seed_pressure_levels_hpa` | Lista obligatoria de uno o más niveles nativos dentro de ese intervalo. La siembra se limita a la intersección del dominio de dibujo con la malla de entrada. |
| `seed_spacing_degrees` | Separación horizontal positiva y finita en grados. Obligatoria. |
| `trail_hours` | Duración positiva obligatoria del rastro pasado. Debe abarcar un número entero de intervalos nativos. La selección debe incluir al menos dos plazos. |
| `substeps_per_data_timestep` | Entero obligatorio de `3` a `1000`. |
| `integration_method` | Obligatorio. `euler` o `runge_kutta`. |
| `interpolation_method` | Obligatorio. `lagranto` o `trilinear`. |
| `sphere_radius`, `tube_radius` | Radios obligatorios en unidades gráficas de Met.3D. Deben cumplir `sphere_radius > tube_radius > 0`. |
| `colour` | Color RGBA obligatorio. |

[Configuración](configuration.md) · [Recetas oficiales](recipes.md)
