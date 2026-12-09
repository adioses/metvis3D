# Reimplementación de las animaciones de Met.3D

Documento temporal de trabajo. Las reglas de entrada, salida y miniatura
parten de [las reglas generales de animación](../../context/animation.md).

## Estructura y ambiente de ejecución

`src/animation/met3D/` concentrará el código, las plantillas nativas y las
sesiones base. Absorberá la preparación que hoy reside en
`src/visualize/met3d_animation.py` y los componentes de `src/visualize/met3D/`
y `met3D/`. Los YAML de producto y de escena se mantienen bajo
`config/met3d/`. El punto de entrada será `scripts/run_met3d_animation.py`.

El lanzador se ejecutará dentro del ambiente del proyecto ya activo. Invocará
`Met3D` y `ffmpeg` desde el `PATH`, sin lanzar otro proceso de Conda ni
consultar `sys.prefix`. Si la instalación requiere `MET3D_BASE` para resolver
mapas y costas, la variable se configura en el ambiente de ejecución.

## Lanzador y modos de trabajo

```bash
python scripts/run_met3d_animation.py \
  --config config/met3d/animations/jet_reimplementation.yaml \
  --netcdf data/standardized/ncep-gfs_20260816_00Z.nc \
  --open
```

`--config` recibe el YAML de animación y `--netcdf` recibe el archivo
estandarizado. Se elige un modo por ejecución.

| Modo | Comportamiento |
|---|---|
| `--open` | Prepara la escena y la abre en Met.3D para revisar actores y cámara. El lanzador espera al cierre de la aplicación antes de aplicar la limpieza. |
| `--render` | Captura los fotogramas de la secuencia, los codifica en MP4 y genera la miniatura si el YAML la solicita. |
| `--frame-hour <horas>` | Exporta un PNG de un plazo nativo concreto para análisis con cámara fija. El plazo se mide desde la referencia del NetCDF. Cuando una capa requiere historia, la captura conserva la secuencia anterior necesaria. |

El lanzador sigue un flujo lineal de lectura del YAML y de los datos
necesarios del NetCDF, preparación de la escena y los actores, ejecución de
Met.3D y entrega de la salida. El NetCDF ya llega estandarizado, con tiempos
de paso uniforme y NoData reconocibles por las librerías. Las comprobaciones
de entrada corresponden al flujo general. Las transformaciones físicas que
requiera una receta, como excluir niveles bajo superficie, se declaran como
parte de su preparación de visualización.

## Archivos temporales

Cada animación genera sus archivos de trabajo bajo `.runtime/` en la raíz
del proyecto, usando la identidad de la corrida y del producto.

```text
.runtime/YYYYMMDD_HHZ__animacion__escena__centro-modelo__software/
```

Aquí se crean la copia de la sesión, los actores, las preferencias, los
fotogramas, el NetCDF de visualización cuando se requiera y el MP4 y JPG
antes de su entrega. Se usa directamente esta carpeta. Una ejecución normal
reemplaza los temporales anteriores de la misma identidad. Las ejecuciones
paralelas usan identidades distintas.

- `--reuse-temporal` valida `visualization.nc` de la misma identidad antes
  de retirar los demás temporales. Regenera la sesión, los actores y los
  fotogramas. Si el archivo falta, está incompleto o es incompatible con el
  origen o la receta de preparación, el proceso falla con esa explicación.
  Durante una preparación nueva, se usa `visualization-preparing.nc` hasta
  que el NetCDF se haya escrito y cerrado.
- `--keep-temporal` conserva todos los archivos de trabajo después de una
  ejecución exitosa. Su valor predeterminado es `false`, por lo que se elimina
  la carpeta de trabajo al finalizar correctamente.
- Las opciones son independientes. Una primera ejecución puede usar
  `--keep-temporal` para guardar el NetCDF de visualización. Una segunda puede
  usar solo `--reuse-temporal` para regenerar el video y eliminar los archivos
  de trabajo al finalizar.
- Ante un error se conservan todos los archivos temporales generados, con
  independencia de `--keep-temporal`, para poder examinar la preparación o el
  render que falló.

## Entrega del producto y errores

El YAML de animación define la carpeta de destino y el patrón del nombre.
Para mostrarse directamente en el catálogo, el nombre es
`YYYYMMDD_HHZ__animacion__escena__centro-modelo__software.mp4` y el destino
es la colección correspondiente bajo la raíz de videos de la web.

FFmpeg escribe el MP4 completo en `.runtime/`. Con `thumbnail: true`, se
genera allí también el JPG del **primer fotograma del video**, con el mismo
nombre base. La entrega empieza cuando se han generado correctamente todos
los archivos solicitados. Se coloca el JPG primero, cuando corresponda, y el
MP4 pasa a su nombre final en último lugar. Si el destino está en otro sistema
de archivos, la copia intermedia usa un nombre sin extensión `.mp4` hasta
completarse, para que el catálogo solo descubra el video terminado.
Regenerar una animación permite reemplazar el MP4 anterior al concluir la
nueva entrega. `--frame-hour` entrega su PNG como resultado independiente.

El log se escribe solo si hay un error y queda en la carpeta de salida del
video. Indica la etapa que falló, el YAML, el NetCDF y el detalle original
del error, incluida la salida del proceso externo cuando corresponda. Si el
fallo impide disponer de la carpeta de salida, el diagnóstico se muestra en
terminal.

## Actores y encuadre

El YAML de escena define el área de referencia y los recursos geográficos.
El YAML de animación selecciona el dominio y define la cámara, las capas y
los parámetros de cada actor. El código traduce esos parámetros al formato
nativo de Met.3D. Una receta que
combine tipos de actor ya implementados se define mediante YAML.

| Actor o elemento | Configuración reutilizable |
|---|---|
| Sección horizontal | Nivel de presión y capas de relleno, contornos o barbas. El YAML puede pedir un nivel exacto o el nativo más próximo. |
| Volumen | Campo directo o derivado, intervalo de presión y modo isosuperficie o DVR. Cada campo de un DVR puede tener su propia función de transferencia. |
| Topografía | Presión superficial para la geometría y un campo de superficie opcional para colorearla. |
| Funciones de transferencia y barras de color | Rangos, unidades, paletas, opacidades y posición de la leyenda. Una sección y un volumen pueden referenciar la misma escala. |
| Textos | Cabecera de modelo y tiempo válido sincronizado, etiquetas y notas, con estilo y posición configurables. |

El campo `domain` selecciona el rectángulo horizontal compartido por las cajas
de escena y de los actores. `netcdf` usa los extremos de `longitude` y
`latitude`, `scene` usa el área de referencia y `intersection` usa el rectángulo
común. Para el recorte se usan sólo los límites geográficos.

`camera.framing: fixed` conserva el origen y los ejes del YAML con cualquiera
de los dominios. `adaptive` conserva la orientación y ajusta el centro y la
distancia al dominio seleccionado y a la proporción del video. DANA usa
`intersection` con cámara fija. El jet usa `intersection` con cámara adaptable.

## Orden de reimplementación

1. Migrar el jet al lanzador único y al actor de volumen en modo
   isosuperficie. Comprobar manualmente apertura, render, encuadre de GFS,
   WRF y ETA, exportación de un plazo, miniatura, entrega, reutilización,
   limpieza y conservación de temporales ante fallos.
2. Migrar DANA para reutilizar la isosuperficie y componer secciones desde
   YAML. Continuar con DANA DVR, friaje, nubosidad y anticiclones para
   comprobar el DVR, las escalas de color y las composiciones por capas. Al
   migrar las recetas, conservar sus rangos de presión y el horizonte de
   120 horas donde está configurado actualmente, y revisar la trayectoria
   de cámara como parte de la configuración de la toma.
3. Tras probar y aprobar los reemplazos, retirar el código anterior, los
   lanzadores sustituidos y la documentación temporal de reimplementación.
