# Comprobaciones provisionales de DANA con isosuperficie

Se usó Met.3D 2.0.0b12.dev2/Nov26 en el ambiente `metvis3d`, con Xvfb, GLX y
Mesa llvmpipe. Xvfb necesita crear un socket gráfico local. Una primera
captura se detuvo en un entorno que bloqueaba ese socket. La preparación de
GFS había concluido y el reintento reutilizó el NetCDF conservado.

Las primeras secciones registran las pruebas de la versión que conservaba
una subcarpeta por intento. La sección «Temporales por identidad» describe
las verificaciones con la estructura vigente.

## Capturas, apertura y render

Las comprobaciones iniciales usaron cámara adaptable. Los comandos preparan
una copia del producto con ese encuadre. Al final se registra la comprobación
del dominio independiente con cámara fija, que es la configuración vigente.

~~~bash
conda activate metvis3d
launcher=scripts/run_met3d_animation.py
dana=config/met3d/animations/south_america_dana_reimplementation.yaml
jet=config/met3d/animations/south_america_jet_reimplementation.yaml
gfs=data/standardized/ncep-gfs_20260816_00Z.nc
eta=data/standardized/ncep-eta_20260620_00Z.nc
out=outputs/tmp_reimplentation
dev=$out/dana_checks
mkdir -p "$dev" /tmp/metvis3d-dana-mesa
export MESA_SHADER_CACHE_DIR=/tmp/metvis3d-dana-mesa
export LP_NUM_THREADS=6
set -o pipefail
prototype=$dev/adaptive.yaml
python - "$dana" "$prototype" <<'PY'
from pathlib import Path
import sys
import yaml

dana, prototype = map(Path, sys.argv[1:])
config = yaml.safe_load(dana.read_text())
config['camera']['framing'] = 'adaptive'
prototype.write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True))
PY

env -u DISPLAY python "$launcher" --config "$prototype" --netcdf "$gfs" \
  --frame-hour 6 --keep-temporal | tee "$dev/gfs-frame.txt"
env -u DISPLAY python "$launcher" --config "$prototype" --netcdf "$gfs" \
  --frame-hour 6 --reuse-temporal --keep-temporal | tee "$dev/gfs-frame-reuse.txt"
# En la primera prueba con ETA, este intento previo a la preparación devuelve 1.
python "$launcher" --config "$prototype" --netcdf "$eta" --frame-hour 0 --reuse-temporal
env -u DISPLAY python "$launcher" --config "$prototype" --netcdf "$eta" \
  --frame-hour 0 --keep-temporal | tee "$dev/eta-frame.txt"

# Ejecutar con un DISPLAY activo y cerrar la ventana. Elegir «No» en «Exiting Met.3D».
python "$launcher" --config "$prototype" --netcdf "$eta" --open --reuse-temporal \
  | tee "$dev/eta-open.txt"

for dataset in "$gfs" "$eta"; do
  env -u DISPLAY python "$launcher" --config "$prototype" --netcdf "$dataset" \
    --render --reuse-temporal | tee "$dev/$(basename "$dataset" .nc)-render.txt"
done

env -u DISPLAY python "$launcher" --config "$jet" --netcdf "$gfs" \
  --frame-hour 0 --keep-temporal | tee "$dev/jet-gfs.txt"
legacy=outputs/met3d/dana/ncep-eta/dana_ncep-eta_20260620_00Z_frame_20260620_0000Z.png
env -u DISPLAY python scripts/run_met3d_dana.py --netcdf "$eta" --frame-hour 0 \
  | tee "$dev/eta-legacy.txt"
mv "$legacy" "$dev/eta-legacy.png"
~~~

- GFS capturó +0, +3 y +6 h y entregó el PNG de +6 h. ETA entregó el PNG de
  +0 h. Ambos miden 1920 × 1080 y muestran la isosuperficie, el relleno de PV,
  las barbas de viento y los contornos de altura geopotencial. El actor de
  volumen registra −5 × 10⁻⁶ en unidades SI y límites de 500 y 250 hPa.
- La sección usa 350 hPa en GFS y 400 hPa en ETA. En ETA, 400 y 300 hPa
  equidistan del nivel solicitado y se mantiene el desempate por la presión
  mayor. Los dominios adaptables fueron O −130°, S −56°, E −10°, N 30° en GFS
  y O −116°, S −54°, E −34°, N 14° en ETA.
- La ventana de ETA abrió con los siete actores de la receta, tiempo inicial
  00 UTC y paso de seis horas. Al cerrar normalmente se eliminó la carpeta
  de esa apertura. La inspección visual de ETA no mostró las paredes oscuras
  asociadas al NoData sin declarar en la corrida examinada durante las
  verificaciones del jet.
- Los renders con `--reuse-temporal` reutilizaron los NetCDF completos que
  habían dejado las capturas. Se regeneraron la sesión y los actores. Al
  concluir se limpiaron las carpetas de los renders y se conservaron las
  ejecuciones marcadas con `--keep-temporal`. Mesa escribió su caché en la
  carpeta declarada por el ambiente.
- El jet generó el PNG de +0 h. Su `dataset.dataset.conf` apunta al directorio
  `data/standardized` y al NetCDF de GFS. El lanzador anterior de DANA también
  generó y verificó un PNG de ETA.

## Encuadre fijo y capas de la sección

~~~bash
python - "$prototype" "$dev" <<'PY'
from pathlib import Path
import sys
import yaml

prototype, dev = map(Path, sys.argv[1:])
for name in ('fixed', 'without_line_contours', 'without_filled_contours',
             'no_thumbnail', 'bad_codec', 'changed_mask', 'exact', 'incomplete', 'wrong_source'):
    config = yaml.safe_load(prototype.read_text())
    config['output']['directory'] = str(dev / name)
    section = next(actor for actor in config['actors'] if actor['type'] == 'horizontal_section')
    if name == 'fixed':
        config['domain'] = 'scene'
        config['camera']['framing'] = 'fixed'
    if name.startswith('without_'):
        section['layers'] = [layer for layer in section['layers']
                             if layer['type'] != name.removeprefix('without_')]
    if name == 'no_thumbnail':
        config['output']['thumbnail'] = False
    if name == 'bad_codec':
        config['output']['video_codec'] = 'codec_inexistente_met3d'
    if name == 'changed_mask':
        config['data_preparation']['variables']['hgtprs']['mask_below_surface'] = False
    if name == 'exact':
        section['level_selection'] = 'exact'
    if name == 'incomplete':
        config['name'] = 'dana_incomplete_check'
    (dev / f'{name}.yaml').write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True))
PY

for dataset in "$gfs" "$eta"; do
  log="$dev/$(basename "$dataset" .nc)-fixed.txt"
  env -u DISPLAY python "$launcher" --config "$dev/fixed.yaml" --netcdf "$dataset" \
    --frame-hour 0 --reuse-temporal --keep-temporal | tee "$log"
  runtime=$(sed -n 's/^Temporales conservados en //p' "$log")
  rg 'MCamera|horizontal2DCoords' "$runtime/animation.session.config" > "$log.camera"
done
cmp "$dev/ncep-gfs_20260816_00Z-fixed.txt.camera" "$dev/ncep-eta_20260620_00Z-fixed.txt.camera"

for layer in line_contours filled_contours; do
  env -u DISPLAY python "$launcher" --config "$dev/without_$layer.yaml" --netcdf "$eta" \
    --frame-hour 0 --reuse-temporal
done

python - "$out" "$dev" <<'PY'
from pathlib import Path
import sys
import numpy as np
from PIL import Image

out, dev = map(Path, sys.argv[1:])
frame = '20260620_00Z__dana__south_america__ncep-eta__met3d_frame_20260620_0000Z.png'
map_area = np.s_[200:1000, 350:1540]
complete = np.asarray(Image.open(out / frame).convert('RGB'))
for layer in ('line_contours', 'filled_contours'):
    variant = np.asarray(Image.open(dev / f'without_{layer}' / frame).convert('RGB'))
    changed_pixels = np.any(complete[map_area] != variant[map_area], axis=-1).sum()
    print(layer, changed_pixels)
    assert changed_pixels > 0
PY
~~~

La cámara y las dos cajas horizontales del encuadre fijo coincidieron en
ambos modelos. El área común fue O −130°, S −60°, E −10°, N 30°. Al retirar
sólo los contornos de altura cambiaron 8911 píxeles del mapa de ETA. Al
retirar sólo el relleno de PV cambiaron 14394, fuera de la leyenda. El
contraste detectó que inicialmente se habían unido dos líneas de la
plantilla de variables. Se corrigió la escritura y se repitieron las
capturas y los renders.

## Máscara y NoData

~~~bash
for model in gfs eta; do
  log="$dev/$model-frame.txt"
  if [ "$model" = gfs ]; then source="$gfs"; log="$dev/gfs-frame-reuse.txt"; else source="$eta"; fi
  runtime=$(sed -n 's/^Temporales conservados en //p' "$log")
  derived=$(find "$runtime" -maxdepth 1 -name 'visualization-*.nc' -print -quit)
  python - "$source" "$derived" <<'PY'
from netCDF4 import Dataset
import numpy as np
import sys

with Dataset(sys.argv[1]) as source, Dataset(sys.argv[2]) as derived:
    assert derived.visualization_complete == 1
    for name in ('time', 'lev', 'latitude', 'longitude'):
        np.testing.assert_array_equal(derived[name][:], source[name][:])
    print(source.model, len(derived['time']), len(derived['lev']))
    for index in (0, len(source['time']) - 1):
        surface = np.ma.masked_invalid(source['pressfc'][index])
        pressure = source['lev'][:].astype(float)[:, None, None] * 100
        below = (pressure > surface.filled(np.nan)[None]) | np.ma.getmaskarray(surface)[None]
        for name in ('pressfc', 'tmpprs', 'ugrdprs', 'vgrdprs', 'hgtprs'):
            original = np.ma.masked_invalid(source[name][index])
            prepared = derived[name][index]
            expected = np.ma.getmaskarray(original)
            if name != 'pressfc':
                expected = expected | below
            np.testing.assert_array_equal(np.ma.getmaskarray(prepared), expected)
            np.testing.assert_array_equal(prepared.data[~expected], original.data[~expected])
            assert derived[name].missing_value == derived[name]._FillValue
            print(source['time'][index], name, expected.sum())
PY
done
~~~

Se conservaron 41 tiempos y 26 niveles en GFS y 21 tiempos y 17 niveles en
ETA. En +0 y +120 h, todos los campos comparados conservaron exactamente sus
valores válidos. Los cuatro campos isobáricos sumaron a la máscara original
los niveles bajo superficie y las columnas sin presión superficial. En ETA,
`pressfc` conservó 2443 celdas NoData en cada uno de los dos plazos revisados.

## Entrega y rechazos

~~~bash
for identity in 20260816_00Z__dana__south_america__ncep-gfs__met3d \
                20260620_00Z__dana__south_america__ncep-eta__met3d; do
  stat -c '%i %s %n' "$out/$identity.mp4"
  ffprobe -v error -select_streams v:0 -count_frames \
    -show_entries stream=codec_name,width,height,pix_fmt,avg_frame_rate,nb_read_frames,duration \
    -of compact=p=0 "$out/$identity.mp4"
  ffmpeg -y -v error -i "$out/$identity.mp4" -frames:v 1 -q:v 2 -update 1 "$dev/$identity.first.jpg"
  cmp "$out/$identity.jpg" "$dev/$identity.first.jpg"
done

env -u DISPLAY python "$launcher" --config "$dev/no_thumbnail.yaml" --netcdf "$eta" \
  --render --reuse-temporal
env -u DISPLAY python "$launcher" --config "$dev/bad_codec.yaml" --netcdf "$eta" \
  --render --reuse-temporal

python "$launcher" --config "$prototype" --netcdf "$eta" --frame-hour 5
python "$launcher" --config "$dev/changed_mask.yaml" --netcdf "$eta" --frame-hour 0 --reuse-temporal
python "$launcher" --config "$dev/exact.yaml" --netcdf "$eta" --frame-hour 0 --reuse-temporal
cp --reflink=auto "$eta" "$dev/eta-source-copy.nc"
python "$launcher" --config "$dev/wrong_source.yaml" --netcdf "$dev/eta-source-copy.nc" \
  --frame-hour 0 --reuse-temporal

eta_run=$(sed -n 's/^Temporales conservados en //p' "$dev/eta-frame.txt")
eta_prepared=$(find "$eta_run" -maxdepth 1 -name 'visualization-*.nc' -print -quit)
incomplete_group=.runtime/20260620_00Z__dana_incomplete_check__south_america__ncep-eta__met3d
mkdir -p "$incomplete_group"
incomplete_run=$(mktemp -d "$incomplete_group/run-XXXXXX")
incomplete_file="$incomplete_run/$(basename "$eta_prepared")"
cp --reflink=auto "$eta_prepared" "$incomplete_file"
python - "$incomplete_file" <<'PY'
from netCDF4 import Dataset
import sys

with Dataset(sys.argv[1], 'r+') as dataset:
    dataset.visualization_complete = 0
PY
python "$launcher" --config "$dev/incomplete.yaml" --netcdf "$eta" --frame-hour 0 --reuse-temporal
python "$launcher" --config "$jet" --netcdf "$gfs" --frame-hour 0 --reuse-temporal
~~~

Para verificar el reemplazo, se registró el inodo con `stat` antes y después
de repetir el render de cada modelo.

| Comprobación | Resultado |
|---|---|
| MP4 y JPG | H.264, 1920 × 1080, yuv420p, 6 fps. GFS entregó 41 fotogramas en 6,833 s y ETA 21 en 3,5 s. Cada JPG coincidió byte a byte con el extraído del primer fotograma de su MP4. Al regenerar cambiaron los inodos de ambos MP4 completos. |
| Miniatura desactivada | El render de ETA entregó sólo el MP4 y limpió su ejecución. |
| Códec inexistente | Código 1. El log de salida identifica la etapa de codificación y conserva `Unknown encoder`. Se preservaron el NetCDF, la sesión y los 21 fotogramas. |
| Temporal ausente, máscara modificada o cambio de archivo de origen | Código 1. El diagnóstico indica que falta un NetCDF completo compatible con el origen y la preparación. |
| Temporal marcado incompleto | Código 1. El diagnóstico indica que la preparación está incompleta. Se probó con una copia desechable y se conservó el archivo preparado de ETA. |
| Nivel exacto ausente y plazo +5 h de ETA | Código 1 en ambos casos. Los diagnósticos identifican el nivel de 350 hPa y el plazo de +5 h, respectivamente. |
| Reutilización con jet | Código 1. La receta del jet lee directamente el NetCDF estandarizado. |

## Captura por lote con DISPLAY activo

Con un `DISPLAY` válido en el ambiente, ambos modos de captura deben abrir
su propio servidor Xvfb. Para comprobarlo se usó un segundo Xvfb como
escritorio de prueba y se observaron sus ventanas con `xwininfo -root -tree`
mientras corría cada comando. Se conservó el NetCDF de las pruebas anteriores
y se configuró una carpeta de salida separada en una copia del YAML.

~~~bash
xvfb_check=$(mktemp -d)
python - "$prototype" "$xvfb_check" <<'PY'
from pathlib import Path
import sys
import yaml

prototype, check = map(Path, sys.argv[1:])
config = yaml.safe_load(prototype.read_text())
config['output']['directory'] = str(check / 'products')
(check / 'dana.yaml').write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True))
PY

# Con DISPLAY activo. Forzar la preferencia heredada por Wayland para probar el aislamiento.
QT_QPA_PLATFORM=wayland XDG_SESSION_TYPE=wayland python "$launcher" \
  --config "$xvfb_check/dana.yaml" --netcdf "$eta" --frame-hour 12 --reuse-temporal
QT_QPA_PLATFORM=wayland XDG_SESSION_TYPE=wayland python "$launcher" \
  --config "$xvfb_check/dana.yaml" --netcdf "$eta" --render --reuse-temporal

python "$launcher" --config "$xvfb_check/dana.yaml" --netcdf "$eta" --open --reuse-temporal
~~~

Con el `DISPLAY` exterior activo, `--frame-hour 12` capturó tres plazos y
entregó el PNG de +12 h. `--render` capturó 21 plazos y entregó el MP4 y su
JPG. Ambos terminaron con código 0 y sin ventanas de Met.3D en el escritorio
de prueba. `--open` mostró la ventana principal en el `DISPLAY` asignado
y terminó con código 0 al cerrarla.

## Dominio independiente de la cámara

~~~bash
domain_check=$(mktemp -d "$out/domain-camera.XXXXXX")
python - "$domain_check" "$dana" "$jet" <<'PY'
from pathlib import Path
import sys
import yaml

check, *recipes = map(Path, sys.argv[1:])
for recipe in recipes:
    config = yaml.safe_load(recipe.read_text())
    config['output']['directory'] = str(check / 'products')
    (check / f"{config['name']}.yaml").write_text(yaml.safe_dump(config, sort_keys=False))
PY

python "$launcher" --config "$domain_check/dana.yaml" --netcdf "$gfs" \
  --frame-hour 6 --reuse-temporal --keep-temporal | tee "$domain_check/gfs-frame.txt"
python "$launcher" --config "$domain_check/dana.yaml" --netcdf "$eta" \
  --frame-hour 12 --reuse-temporal --keep-temporal | tee "$domain_check/eta-frame.txt"
# Cerrar la ventana y elegir «No» en «Exiting Met.3D».
python "$launcher" --config "$domain_check/dana.yaml" --netcdf "$eta" \
  --open --reuse-temporal --keep-temporal | tee "$domain_check/eta-open.txt"
python "$launcher" --config "$domain_check/jet.yaml" --netcdf "$gfs" \
  --frame-hour 0 --keep-temporal | tee "$domain_check/jet-frame.txt"

for check in gfs-frame eta-frame eta-open; do
  runtime=$(sed -n 's/^Temporales conservados en //p' "$domain_check/$check.txt")
  rg 'MCamera' "$runtime/animation.session.config" > "$domain_check/$check.camera"
  rg 'horizontal2DCoords' "$runtime/bounding_boxes.bbox.conf"
done
cmp "$domain_check/eta-open.camera" "$domain_check/eta-frame.camera"
cmp "$domain_check/gfs-frame.camera" "$domain_check/eta-frame.camera"
~~~

GFS y ETA produjeron los PNG de +6 y +12 h, respectivamente, a 1920 × 1080.
La apertura de ETA y ambas capturas conservaron exactamente los nueve
valores de cámara de DANA. Las cajas compartidas usaron O −130°, S −56°,
E −10°, N 30° en GFS y O −116°, S −54°, E −34°, N 14° en ETA. El jet
conservó el encuadre adaptable, usó la misma intersección de GFS y generó
el PNG de +0 h leyendo el NetCDF estandarizado.

Al generar sesiones con un área de escena de prueba que intersectaba
parcialmente la malla de ETA, se verificaron las seis combinaciones de
dominio y cámara. Las cajas cambiaron según `intersection`, `netcdf` y
`scene`. La cámara fija fue idéntica en los tres dominios y el origen
adaptable cambió en cada uno.

## Temporales por identidad

Se usaron copias de los YAML de DANA y del jet con destinos de desarrollo
separados. Para provocar un fallo se usó otra copia de DANA con
`output.video_codec: codec_inexistente_met3d`.

~~~bash
runtime_check=$(mktemp -d "$out/runtime-check.XXXXXX")
python - "$runtime_check" "$dana" "$jet" <<'PY'
from pathlib import Path
import sys
import yaml

check, dana, jet = map(Path, sys.argv[1:])
for name, recipe in (('dana', dana), ('jet', jet), ('bad_codec', dana)):
    config = yaml.safe_load(recipe.read_text())
    config['output']['directory'] = str(check / name)
    if name == 'bad_codec':
        config['output']['video_codec'] = 'codec_inexistente_met3d'
    (check / f'{name}.yaml').write_text(yaml.safe_dump(config, sort_keys=False))
PY

eta_work=.runtime/20260620_00Z__dana__south_america__ncep-eta__met3d
jet_work=.runtime/20260816_00Z__jet__south_america__ncep-gfs__met3d

python "$launcher" --config "$runtime_check/dana.yaml" --netcdf "$eta" --render --keep-temporal &
eta_job=$!
python "$launcher" --config "$runtime_check/jet.yaml" --netcdf "$gfs" --frame-hour 0 &
jet_job=$!
wait "$eta_job"
wait "$jet_job"
test ! -e "$jet_work"
test -f "$eta_work/visualization.nc"
stat -c '%i %n' "$eta_work/visualization.nc"

python "$launcher" --config "$runtime_check/dana.yaml" --netcdf "$eta" \
  --frame-hour 12 --reuse-temporal --keep-temporal
stat -c '%i %n' "$eta_work/visualization.nc"
find "$eta_work/frames" -maxdepth 1 -name 'frame*.png'
python "$launcher" --config "$runtime_check/dana.yaml" --netcdf "$eta" \
  --frame-hour 0 --reuse-temporal
test ! -e "$eta_work"

# Devuelve 1 y conserva la captura para diagnóstico.
python "$launcher" --config "$runtime_check/bad_codec.yaml" --netcdf "$eta" --render
rg 'Unknown encoder' "$runtime_check"/bad_codec/*.error.log
find "$eta_work/frames" -maxdepth 1 -name 'frame*.png' | wc -l
# Con un DISPLAY activo, cerrar la ventana y elegir «No» en «Exiting Met.3D».
python "$launcher" --config "$runtime_check/dana.yaml" --netcdf "$eta" --open --reuse-temporal
test ! -e "$eta_work"
~~~

- El render de DANA con ETA y la captura del jet con GFS funcionaron en
  paralelo. DANA dejó los 21 PNG y `visualization.nc` directamente bajo su
  carpeta de trabajo con `--keep-temporal`. El jet eliminó su carpeta.
- La captura reutilizada de +12 h conservó el inodo de `visualization.nc`
  y reemplazó los 21 PNG anteriores por tres. La captura siguiente, con
  reutilización y sin conservación, eliminó toda la carpeta de ETA.
- El NetCDF ausente, el marcado incompleto y una receta con una máscara
  diferente dieron código 1. El intento con el NetCDF ausente no creó una
  carpeta. Los otros dos dejaron intactos los 21 fotogramas ya generados.
- FFmpeg rechazó el códec de prueba con `Unknown encoder`. El log quedó en
  el destino de desarrollo y la carpeta de trabajo conservó la sesión, el
  NetCDF y los 21 PNG.
- `--open` reutilizó ese NetCDF y eliminó la carpeta al cerrar normalmente.
  Al concluir las pruebas se retiraron los temporales anteriores y se
  comprobó que `.runtime` quedó vacía.
