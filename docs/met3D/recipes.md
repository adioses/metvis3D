# Recetas de Met.3D

Las recetas descritas aquí usan la escena `south_america`, el lanzador común
y entradas estandarizadas. Producen video H.264 con `libx264`, en
1920 × 1080, formato `yuv420p` y con miniatura JPG. Jet usa 10 fps, Yaku
usa 8 fps y las demás usan 6 fps. Los parámetros completos de cada
composición están en su YAML. [Escena Sudamérica](../../config/met3d/scenes/south_america.yaml) ·
[Guía de operación](../animations.md#met3d).

| Receta | Dominio y cámara | Plazos |
| --- | --- | --- |
| [Jet](#jet) | `intersection`, `adaptive` | Todos los nativos |
| [DANA](#dana) | `intersection`, `fixed` | Todos los nativos |
| [DANA DVR](#dana-dvr) | `intersection`, `fixed` | Todos los nativos |
| [Friaje](#friaje) | `intersection`, `adaptive` | Todos los nativos |
| [Anticiclones](#anticiclones) | `intersection`, `fixed` | +0 a +120 h |
| [Nubosidad](#nubosidad) | `scene`, `fixed` | +0 a +120 h |
| [Nubosidad con contornos](#nubosidad-con-contornos) | `scene`, `fixed` | +0 a +120 h |
| [Ciclón Yaku](#ciclón-yaku) | `intersection`, `fixed` ortográfica | Ventana configurable, +48 a +335 h en el YAML versionado |

La compatibilidad se determina por los campos, las unidades y los niveles
que requiere cada composición. Las opciones compartidas se describen en
[configuración](configuration.md) y [actores](actors.md).

## Jet

[Receta `jet.yaml`](../../config/met3d/animations/jet.yaml).

Muestra la corriente en chorro mediante una isosuperficie de rapidez de
50 m/s entre 500 y 100 hPa. Met.3D deriva `wind_speed` de `ugrdprs` y
`vgrdprs`. `pressfc` representa el relieve. La receta lee el NetCDF directamente.

El umbral se cambia con `isovalue` y la capa con `pressure`. La cámara
adaptable ajusta el encuadre a la intersección de la escena y la malla de
entrada. `camera.viewport_fraction` controla el margen a su alrededor.

## DANA

[Receta `dana.yaml`](../../config/met3d/animations/dana.yaml).

Muestra una isosuperficie de vorticidad potencial baroclínica de −4 PVU entre
500 y 250 hPa. Met.3D deriva la vorticidad potencial de `tmpprs`, `ugrdprs`
y `vgrdprs`. La sección horizontal solicita 350 hPa, elige el nivel nativo
más próximo y combina relleno de PV entre −10 y −2 PVU, barbas de viento e
isolíneas de `hgtprs` cada 120 gpm. El temporal aplica la máscara bajo
superficie usando `pressfc`.

Los ajustes propios son `isovalue`, el intervalo vertical del volumen y
el nivel solicitado en `pressure_hpa`. La conversión entre PVU y unidades
nativas se declara con `value_scale`.

## DANA DVR

[Receta `dana_dvr.yaml`](../../config/met3d/animations/dana_dvr.yaml).

Representa el volumen de vorticidad potencial entre 500 y 250 hPa mediante
renderizado directo de volumen. Comparte los insumos, el relieve y la
sección horizontal de DANA. El DVR reutiliza la escala de la capa de PV
de la sección con `style.colour_reference` y la recorta al umbral inclusivo
de −2 PVU. La opacidad es `0.7` y los valores por debajo del mínimo de la
escala conservan el color del extremo.

El umbral se ajusta con `style.threshold`, en PVU. Para cambiar conjuntamente
la escala del plano y del volumen, edite el relleno de la sección que sirve
de referencia.

## Friaje

[Receta `friaje.yaml`](../../config/met3d/animations/friaje.yaml).

Combina humedad relativa superior a 70 % y temperatura potencial
equivalente inferior a 320 K en un DVR de dos campos, entre 1000 y 700 hPa.
El primer campo es `rhprs`. El segundo es `equivalent_potential_temperature`,
derivado en Met.3D a partir de `tmpprs` y `spfhprs`. `pressfc` da forma al
relieve y permite enmascarar niveles bajo superficie. La temperatura y la
humedad específica también se enmascaran fuera de la capa del volumen.

Cada entrada de `fields` controla su umbral, color y opacidad de forma
independiente. La receta usa `hot_wind` con opacidad `0.2` para la humedad
relativa y `YlGnBu` con opacidad `0.6` para la temperatura potencial equivalente.
El intervalo definido en `pressure` se comparte con las máscaras verticales
de las dos variables de entrada del diagnóstico.

## Anticiclones

[Receta `anticyclones.yaml`](../../config/met3d/animations/anticyclones.yaml).

Proyecta bandas e isobaras de presión reducida al nivel del mar sobre el
relieve de `pressfc`. `field.by_model` selecciona `presmsl` para `ecmwf-ifs`
y `prmslmsl` para `ncep-gfs`. Ambos campos usan Pa y la
[paleta de presión](../../assets/colormaps/mean_sea_level_pressure.yaml)
usa hPa mediante `value_scale: 0.01`. La capa de viento del producto usa
barbas de `ugrdprs` y `vgrdprs` en el nivel nativo exacto de 925 hPa.

Los límites de color y las isobaras se controlan mediante la paleta y el
bloque `lines`. La receta incluye una variante `wind_particles` desactivada.
En una receta que use esa variante, active las partículas y desactive
`wind_925`. Se requiere `vvelprs` en `Pa/s` además de las dos componentes
horizontales y de los niveles de siembra configurados. La variante establece
rastros de seis horas y niveles de siembra de 925, 850 y 700 hPa.

## Nubosidad

[Receta `clouds.yaml`](../../config/met3d/animations/clouds.yaml).

Combina la nubosidad isobárica `tcdcprs` de GFS, la precipitación acumulada
`apcpsfc` sobre el relieve y barbas en el nivel nativo exacto de 925 hPa.
El DVR nuboso abarca 1000–100 hPa. La opacidad crece por encima de 20 %
hasta `0.18` al 100 %. La preparación aplica máscara bajo superficie a la
nubosidad y al viento.

La lluvia se expresa en milímetros de lámina de agua, con equivalencia
numérica de 1 kg/m² a 1 mm. `shading` define la escala continua `rainbow`
de 10 a 200 mm, con opacidad `0.4`. El campo debe contener el acumulado
desde la inicialización y conservar el NoData del plazo +0 h. Se pueden
ajustar la escala y opacidad de lluvia en `shading`, y el umbral nuboso
en el `style` del DVR.

## Nubosidad con contornos

[Receta `clouds_contours.yaml`](../../config/met3d/animations/clouds_contours.yaml).

Usa los mismos campos, máscara bajo superficie, encuadre y corte temporal de
Nubosidad. Representa la precipitación `apcpsfc` por bandas proyectadas sobre
`pressfc`. La [paleta de lluvia](../../assets/colormaps/accumulated_precipitation.yaml)
deja transparente el intervalo por debajo de 1 mm y aplica alfa `0.6` a las
bandas visibles. La leyenda coloca los valores altos arriba y rotula los
umbrales seleccionados en `legend.tick_values`.

Los cortes y la opacidad de la lluvia se ajustan en la paleta. Las muestras
y sus rótulos se ajustan con `legend` dentro de `surface_filled_contours`.

## Ciclón Yaku

Yaku es una receta histórica de ejecución manual. Usa el mismo lanzador de
Met.3D para animar distintos cortes del caso a partir de NetCDF compatibles.
[Receta `yaku.yaml`](../../config/met3d/animations/yaku.yaml) ·
[Ejecución y selección de la ventana](../animations.md#caso-histórico-ciclón-yaku).

La composición usa `pressfc` para representar el relieve e isobaras oceánicas
de `presmsl` de 980 a 1040 hPa, cada 2 hPa. Las líneas de corriente se calculan
con el viento instantáneo de cada tiempo válido. La selección de semillas
favorece el giro ciclónico y mantiene un banco común durante el caso. El color
de las líneas representa la vorticidad relativa en unidades de 10⁻⁵ s⁻¹.

| Campo de entrada | Unidades | Uso |
| --- | --- | --- |
| `pressfc` | `Pa` | Relieve mostrado y exclusión de niveles bajo superficie. |
| `presmsl` | `Pa` o `hPa` | Presión reducida al nivel del mar. Las isobaras se trazan en hPa. |
| `ugrdprs`, `vgrdprs` | `m/s` | Componentes horizontales del viento. |
| `vvelprs` | `Pa/s` | Velocidad vertical en coordenadas de presión. |
| `hgtprs` | `gpm` | Altura geopotencial para limitar el trazado respecto al terreno y en altura. |

La malla horizontal debe ser regular dentro del dominio de trabajo y tener
al menos dos puntos por eje. La coordenada `lev` debe incluir los niveles
nativos de siembra configurados en `seed_pressure_levels_hpa`, de 1000 a
600 hPa en el YAML versionado. Los tiempos deben estar en orden cronológico
y tener paso uniforme dentro del corte. El caso de referencia usa ERA5 horario.

`data_preparation.terrain_file` apunta al GeoTIFF ETOPO 2022 de 60 segundos
de arco en `assets/dem/etopo/`. Es un recurso local que debe cubrir la malla
del dominio. Se usa para la máscara de las isobaras oceánicas y para excluir
las líneas de corriente que cruzan el terreno.

[Guía de operación](../animations.md) · [Configuración](configuration.md) ·
[Referencia de actores](actors.md)
