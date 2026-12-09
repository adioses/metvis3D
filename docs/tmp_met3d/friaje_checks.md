# Comprobaciones provisionales de Friaje en Met.3D

Se usó Met.3D 2.0.0b12.dev2/Nov26 con Xvfb, GLX y Mesa llvmpipe. Los comandos
se ejecutan desde la raíz del proyecto, en una sesión con acceso a los sockets
de X11. El aislamiento de la terminal inicial impidió que Xvfb abriera esos
sockets. Las capturas se completaron en una terminal con ese acceso.

## Capturas, apertura y render de GFS y ETA

La comparación con el lanzador anterior se hizo con `domain: scene` y
`camera.framing: fixed`. El siguiente bloque recupera esa toma en una
copia temporal de la receta.

```bash
conda activate metvis3d
export QT_QPA_PLATFORM=xcb LP_NUM_THREADS=4
launcher=scripts/run_met3d_animation.py
gfs=data/standardized/ncep-gfs_20260816_00Z.nc
eta=data/standardized/ncep-eta_20260620_00Z.nc
out=outputs/tmp_reimplentation
check=$(mktemp -d)
recipe="$check/friaje_reimplementation.yaml"

python - config/met3d/animations/friaje_reimplementation.yaml "$recipe" <<'PY'
from pathlib import Path
import sys
import yaml

source, target = map(Path, sys.argv[1:])
config = yaml.safe_load(source.read_text())
config['domain'] = 'scene'
config['camera']['framing'] = 'fixed'
target.write_text(yaml.safe_dump(config, sort_keys=False))
PY

python scripts/run_met3d_friaje.py --netcdf "$gfs" --frame-hour 6
python "$launcher" --config "$recipe" --netcdf "$gfs" --frame-hour 6 --keep-temporal
# Revisar el NetCDF preparado según la sección siguiente antes de renderizar.
python "$launcher" --config "$recipe" --netcdf "$gfs" --render --reuse-temporal

python scripts/run_met3d_friaje.py --netcdf "$eta" --frame-hour 0
python "$launcher" --config "$recipe" --netcdf "$eta" --frame-hour 0 --keep-temporal
# En DISPLAY activo o Xvfb, revisar la escena y elegir «No» al cerrar Met.3D.
xvfb-run -a --server-args='-screen 0 1920x1080x24 +extension GLX +render -noreset' \
  python "$launcher" --config "$recipe" --netcdf "$eta" --open --reuse-temporal --keep-temporal

python - "$recipe" "$check" <<'PY'
from pathlib import Path
import sys
import yaml

recipe, check = map(Path, sys.argv[1:])
for index, name in enumerate(('rh_only', 'tpe_only')):
    config = yaml.safe_load(recipe.read_text())
    volume = next(actor for actor in config['actors'] if actor['type'] == 'volume')
    volume['fields'] = [volume['fields'][index]]
    config['output']['directory'] = str(check / name)
    (check / f'{name}.yaml').write_text(yaml.safe_dump(config, sort_keys=False))
PY

for field in rh_only tpe_only; do
  python "$launcher" --config "$check/$field.yaml" --netcdf "$eta" \
    --frame-hour 0 --reuse-temporal --keep-temporal
done
# Revisar el NetCDF preparado de ETA antes de limpiar su carpeta.
python "$launcher" --config "$recipe" --netcdf "$eta" --render --reuse-temporal

for case in 'gfs 20260816_00Z' 'eta 20260620_00Z'; do
  read -r model run <<< "$case"
  name="${run}__friaje__south_america__ncep-${model}__met3d"
  test ! -e ".runtime/$name" || exit 1
  ffprobe -v error -select_streams v:0 -count_frames \
    -show_entries stream=codec_name,width,height,pix_fmt,avg_frame_rate,nb_read_frames,duration \
    -of compact=p=0 "$out/$name.mp4"
  ffmpeg -y -v error -i "$out/$name.mp4" -frames:v 1 -q:v 2 -update 1 "$check/$model-first.jpg"
  cmp "$out/$name.jpg" "$check/$model-first.jpg" || exit 1
done
```

La comparación usa los PNG de GFS a +6 h y los de ETA a +0 h. La receta
vigente entrega sus capturas bajo `outputs/met3d/friaje/ncep-<modelo>/` y
la provisional bajo `outputs/tmp_reimplentation/`. El rectángulo de la
escena se mantiene entre −130° y −10° de longitud y entre −60° y 30° de
latitud. En ETA se ve la huella del modelo dentro de ese rectángulo. La
cámara conserva la toma original redondeada a cuatro decimales. Las
leyendas de RH y TPE conservan sus respectivos lados, rangos y paletas. Los
recortes de ambas leyendas coincidieron píxel a píxel. Sobre la imagen
completa, la diferencia absoluta media por canal fue de 0,289 unidades RGB
en GFS y 0,194 en ETA, en la escala de 0 a 255.

La apertura de ETA mostró un raycaster, las dos funciones de transferencia
activas, el relieve de presión superficial y la hora válida inicial. La
sesión cerró normalmente al elegir «No». En las variantes de ETA se observó
RH por separado, TPE derivada por separado y la composición de ambos en el
mismo plazo. La receta conjunta carga primero `rhprs` y después la TPE
nativa derivada de `tmpprs` y `spfhprs`.

```bash
python - "$out" "$check" <<'PY'
from pathlib import Path
import sys
import numpy as np
from PIL import Image

out, check = map(Path, sys.argv[1:])
for model, run, valid in (('gfs', '20260816_00Z', '20260816_0600Z'),
                          ('eta', '20260620_00Z', '20260620_0000Z')):
    old = Path(f'outputs/met3d/friaje/ncep-{model}/friaje_ncep-{model}_{run}_frame_{valid}.png')
    new = out / f'{run}__friaje__south_america__ncep-{model}__met3d_frame_{valid}.png'
    first, second = [np.asarray(Image.open(path).convert('RGB'), dtype='i2') for path in (old, new)]
    for area in (np.s_[100:390, 0:125], np.s_[100:445, 1710:1920]):
        np.testing.assert_array_equal(first[area], second[area])
    print(model, np.abs(first - second).mean())
    if model == 'eta':
        for field in ('rh_only', 'tpe_only'):
            path = next((check / field).glob('*.png'))
            isolated = np.asarray(Image.open(path).convert('RGB'))
            area = np.s_[270:810, 465:1455]
            changed = np.any(isolated[area] != second[area], axis=-1).sum()
            assert changed > 0
            print(field, changed, 'píxeles distintos del DVR conjunto en el área central')
PY
```

Los videos usaron H.264, 1920 × 1080, 6 fps y yuv420p. GFS entregó 41
fotogramas (6,833 s) y ETA 21 (3,5 s), desde +0 h hasta +120 h en ambos
casos. Cada JPG coincidió byte a byte con el primer fotograma del MP4.
La reutilización validó los datos preparados antes de regenerar escena y
fotogramas, y los renders completos eliminaron su carpeta `.runtime`.

## Preparación y NoData

Ejecutar el bloque tras cada captura conjunta con `--keep-temporal` y antes
de su render completo. Para GFS usar `gfs 20260816_00Z 2` y para ETA usar
`eta 20260620_00Z 0`. El último argumento es el índice del plazo comparado.

```bash
python - gfs 20260816_00Z 2 <<'PY'
from pathlib import Path
import sys
from netCDF4 import Dataset
import numpy as np

model, run, time_index = sys.argv[1:]
root = Path(f'.runtime/{run}__friaje__south_america__ncep-{model}__met3d')
source_file = f'data/standardized/ncep-{model}_{run}.nc'
old_file = f'met3D/.runtime/ncep-{model}/{run}/friaje/above_surface.nc'
with Dataset(source_file) as source, Dataset(root / 'visualization.nc') as new, Dataset(old_file) as old:
    assert set(new.variables) == {'time', 'lev', 'latitude', 'longitude', 'pressfc', 'rhprs', 'tmpprs', 'spfhprs'}
    for name in ('time', 'lev', 'latitude', 'longitude'):
        np.testing.assert_array_equal(new[name][:], source[name][:])
    index = int(time_index)
    levels = source['lev'][:]
    surface = np.ma.masked_invalid(source['pressfc'][index])
    underground = ((levels[:, None, None] * 100. > surface.filled(np.nan)[None, :, :])
                   | np.ma.getmaskarray(surface)[None, :, :])
    assert underground.any()
    for name in ('pressfc', 'rhprs', 'tmpprs', 'spfhprs'):
        field = np.ma.masked_invalid(source[name][index])
        mask = np.ma.getmaskarray(field)
        if name != 'pressfc':
            mask = mask | underground
        if name in ('tmpprs', 'spfhprs'):
            mask = mask | ((levels > 1000) | (levels < 700))[:, None, None]
        assert new[name].missing_value == new[name]._FillValue == source[name].missing_value
        for result in (new, old):
            actual = result[name][index]
            np.testing.assert_array_equal(np.ma.getmaskarray(actual), mask)
            np.testing.assert_array_equal(actual.data[~mask], field.data[~mask])
        print(model, name, int(mask.sum()), 'NoData de', mask.size)
    print(model, len(new['time']), 'plazos,', len(levels), 'niveles nativos')
PY
```

El NetCDF conservó los 26 niveles nativos de GFS y los 17 de ETA. En el
plazo revisado, las cuatro variables coincidieron con la preparación
anterior en las máscaras y en cada valor válido. En ETA hubo 2 443 NoData
en `pressfc`, 168 296 en `rhprs` y 553 701 en cada una de las dos entradas
de TPE. `missing_value` y `_FillValue` conservaron el mismo valor declarado
en ambos modelos. Se mantuvo la máscara de niveles fuera de 1000–700 hPa
para las entradas de TPE, y el raycaster limitó la visualización de RH a
esa misma capa.

## Transparencia en los límites estrictos

El caso de control usa la malla submuestreada de ETA y valores homogéneos
por plazo. Se inyecta la TPE como campo directo de control para que el valor
que recibe el raycaster sea exactamente representable. La prueba de las
corridas reales anterior usa la TPE derivada por Met.3D.

```bash
python - "$recipe" "$eta" "$check" <<'PY'
from pathlib import Path
import sys
from netCDF4 import Dataset
import yaml

recipe, eta, check = map(Path, sys.argv[1:])
with Dataset(eta) as source, Dataset(check / 'thresholds.nc', 'w') as probe:
    probe.setncatts({key: source.getncattr(key) for key in ('forecast_date', 'center', 'model')})
    coords = {'time': source['time'][:7], 'lev': source['lev'][:],
              'latitude': source['latitude'][::3], 'longitude': source['longitude'][::3]}
    for name, values in coords.items():
        probe.createDimension(name, len(values))
        coordinate = probe.createVariable(name, source[name].dtype, (name,))
        coordinate.setncatts({key: source[name].getncattr(key) for key in source[name].ncattrs()})
        coordinate[:] = values
    for name, units, values in (('tpe_probe', 'K', (321, 320, 315, 320, 315, 315, 321)),
                                ('rhprs', '%', (69, 70, 70, 75, 75, 69, 75))):
        fill = source['rhprs']._FillValue
        field = probe.createVariable(name, 'f4', tuple(coords), fill_value=fill)
        field.units = units
        field.missing_value = fill
        for index, value in enumerate(values):
            field[index] = value

recipe = yaml.safe_load(recipe.read_text())
volume = next(actor for actor in recipe['actors'] if actor['type'] == 'volume')
volume['fields'][1]['field'] = {'name': 'tpe_probe'}
recipe['name'] = 'friaje_threshold_check'
recipe['actors'] = [volume]
recipe.pop('data_preparation')
recipe['output']['directory'] = str(check / 'thresholds')
(check / 'thresholds.yaml').write_text(yaml.safe_dump(recipe, sort_keys=False))
PY

python "$launcher" --config "$check/thresholds.yaml" --netcdf "$check/thresholds.nc" \
  --frame-hour 36 --keep-temporal
probe_work=.runtime/20260620_00Z__friaje_threshold_check__south_america__ncep-eta__met3d
python - "$probe_work" <<'PY'
from pathlib import Path
import sys
import numpy as np
from PIL import Image

frames = sorted((Path(sys.argv[1]) / 'frames').glob('frame-*.png'))
images = [np.asarray(Image.open(frame).convert('RGB')) for frame in frames]
assert len(images) == 7
for first, second in ((0, 1), (2, 5), (3, 6)):
    np.testing.assert_array_equal(images[first], images[second])
for label, image in zip(((321, 69), (320, 70), (315, 70), (320, 75), (315, 75), (315, 69), (321, 75)), images):
    print(label, np.any(image != images[0], axis=-1).sum())
assert all(np.any(image != images[0]) for image in images[2:])
assert all(np.any(images[4] != image) for image in images[2:4])
PY
```

| TPE (K) | RH (%) | Píxeles distintos del fondo de control |
| ---: | ---: | ---: |
| 321 | 69 | 0 |
| 320 | 70 | 0 |
| 315 | 70 | 353 206 |
| 320 | 75 | 349 530 |
| 315 | 75 | 353 416 |
| 315 | 69 | 353 206 |
| 321 | 75 | 349 530 |

Con ambos campos visibles, la imagen también difirió de cada campo aislado.
Con sólo un campo visible, la imagen fue idéntica al cambiar el otro entre
su umbral exacto y un valor fuera del intervalo visible.
El extremo superior de TPE se serializó como `319.9999694824219` K y el
inferior de RH como `70.00000762939453` %, los vecinos float32 en dirección
al intervalo visible. Las opacidades fueron 0,6 para YlGnBu invertida y
0,2 para hot_wind invertida, con sus leyendas de 250 a 320 K y de 70 a 100 %.

## Regresión de DANA DVR

Se comparó ETA a +0 h con el motor de `d289732`, usando el mismo NetCDF
preparado para ambos motores. El PNG coincidió byte a byte. DANA conservó
el enlace a la escala HCL de la sección, el corte inclusivo en −2 PVU y la
selección de 400 hPa como nivel nativo de la sección de ETA.

```bash
mkdir -p "$check/baseline"
git archive d289732 src/animation/met3D | tar -x -C "$check/baseline"
sed "s|directory: outputs/tmp_reimplentation|directory: $check/dana|" \
  config/met3d/animations/dana_dvr_reimplementation.yaml > "$check/dana.yaml"
python "$launcher" --config "$check/dana.yaml" --netcdf "$eta" --frame-hour 0 --keep-temporal
sed -e 's/name: dana_dvr/name: dana_dvr_baseline/' -e "s|$check/dana|$check/dana-baseline|" \
  "$check/dana.yaml" > "$check/dana-baseline.yaml"
dana_work=.runtime/20260620_00Z__dana_dvr__south_america__ncep-eta__met3d
baseline_work=.runtime/20260620_00Z__dana_dvr_baseline__south_america__ncep-eta__met3d
mkdir "$baseline_work"
cp --reflink=auto "$dana_work/visualization.nc" "$baseline_work/visualization.nc"
PYTHONPATH="$check/baseline/src" python - "$check/dana-baseline.yaml" "$eta" <<'PY'
from pathlib import Path
import sys
from animation.met3D.animation import run_animation

recipe, eta = map(Path, sys.argv[1:])
raise SystemExit(run_animation(Path.cwd(), recipe, eta, mode='frame', frame_hour=0,
                               keep_temporal=False, reuse_temporal=True))
PY
cmp "$check"/dana/*png "$check"/dana-baseline/*png
cp "$check"/dana/*png "$out/"
```

Se conservaron los MP4, JPG y PNG de Friaje provisional y la captura de
regresión de DANA DVR bajo `outputs/tmp_reimplentation/`. Se retiraron las
carpetas de trabajo de las sondas, las variantes, los diagnósticos y las
capturas auxiliares del lanzador anterior usadas en la comparación.

```bash
# Retirar únicamente las carpetas y capturas auxiliares creadas para esta comprobación.
rm -r -- "$check" "$probe_work" "$dana_work" \
  met3D/.runtime/ncep-gfs/20260816_00Z/friaje \
  met3D/.runtime/ncep-eta/20260620_00Z/friaje
rm -- outputs/met3d/friaje/ncep-gfs/friaje_ncep-gfs_20260816_00Z_frame_20260816_0600Z.png \
  outputs/met3d/friaje/ncep-eta/friaje_ncep-eta_20260620_00Z_frame_20260620_0000Z.png
```
