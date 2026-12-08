# Comprobaciones provisionales de DANA DVR en Met.3D

Se usó Met.3D 2.0.0b12.dev2/Nov26 con Xvfb, GLX y Mesa llvmpipe. La receta
provisional comparte con DANA en isosuperficie la cámara fija, el dominio
`intersection`, la preparación bajo superficie y la sección horizontal.

## Comparación en el mismo plazo y render completo

~~~bash
conda activate metvis3d
launcher=scripts/run_met3d_animation.py
dvr=config/met3d/animations/south_america_dana_dvr_reimplementation.yaml
iso=config/met3d/animations/south_america_dana_reimplementation.yaml
eta=data/standardized/ncep-eta_20260620_00Z.nc
out=outputs/tmp_reimplentation
check=$(mktemp -d "$out/dvr-check.XXXXXX")

python - "$iso" "$check" <<'PY'
from pathlib import Path
import sys
import yaml

iso, check = map(Path, sys.argv[1:])
recipe = yaml.safe_load(iso.read_text())
recipe['output']['directory'] = str(check / 'iso')
(check / 'iso.yaml').write_text(yaml.safe_dump(recipe, sort_keys=False))
PY

for case in 'gfs 20260816_00Z 6' 'eta 20260620_00Z 0'; do
  read -r model run hour <<< "$case"
  source="data/standardized/ncep-${model}_${run}.nc"
  dvr_work=".runtime/${run}__dana_dvr__south_america__ncep-${model}__met3d"
  iso_work=".runtime/${run}__dana__south_america__ncep-${model}__met3d"
  python "$launcher" --config "$dvr" --netcdf "$source" --frame-hour "$hour" --keep-temporal

  # Usar el mismo NetCDF preparado para comparar el cambio del actor de volumen.
  mkdir "$iso_work"
  cp --reflink=auto "$dvr_work/visualization.nc" "$iso_work/visualization.nc"
  python "$launcher" --config "$check/iso.yaml" --netcdf "$source" --frame-hour "$hour" --reuse-temporal

  if [ "$model" = eta ]; then
    # Con DISPLAY activo, cerrar la ventana con «No» en el diálogo de guardado.
    python "$launcher" --config "$dvr" --netcdf "$eta" --open --reuse-temporal --keep-temporal
  fi
  python "$launcher" --config "$dvr" --netcdf "$source" --render --reuse-temporal
  test ! -e "$dvr_work" && test ! -e "$iso_work"

  video="$out/${run}__dana_dvr__south_america__ncep-${model}__met3d"
  ffprobe -v error -select_streams v:0 -count_frames \
    -show_entries stream=codec_name,width,height,pix_fmt,avg_frame_rate,nb_read_frames,duration \
    -of compact=p=0 "$video.mp4"
  ffmpeg -y -v error -i "$video.mp4" -frames:v 1 -q:v 2 -update 1 "$check/$model-first.jpg"
  cmp "$video.jpg" "$check/$model-first.jpg"
done
~~~

- GFS se comparó a +6 h y ETA a +0 h, con los mismos datos preparados y la
  misma cámara en isosuperficie y DVR. La sección conservó 350 hPa en GFS y
  eligió 400 hPa en ETA con el desempate por la presión mayor.
- El volumen usa el raycaster en modo DVR y la capa de 500 a 250 hPa. Su
  función de transferencia conserva la rampa HCL, con límites de −10 a
  −2 PVU, opacidad 0.7 y 256 pasos. La sección conserva ocho bandas. La
  leyenda DVR aparece a la izquierda y la de la sección a la derecha. En
  GFS, algunas etiquetas de presión de la caja se superponen parcialmente
  con la leyenda derecha al usar la toma fija de DANA.
- La apertura de ETA mostró el volumen y ambas leyendas y se cerró
  normalmente. El jet también entregó un PNG de GFS a +0 h en
  isosuperficie. Los lanzadores y las recetas anteriores siguen disponibles.
- GFS entregó 41 fotogramas en 6,833 s y ETA 21 en 3,5 s. Los dos MP4
  fueron H.264 de 1920 × 1080 a 6 fps y yuv420p. Los JPG coincidieron
  byte a byte con el primer fotograma de cada MP4. Los renders limpiaron sus
  carpetas y se retiró el temporal de la prueba de umbral tras inspeccionarlo.

## Umbral y extensión de color

Se generó un NetCDF de control sobre las coordenadas de ETA. Los valores de
PV por plazo fueron −1.9, −2, −10 y −11 PVU. La sección de referencia se
ubicó en 100 hPa con 0 PVU para que sus contornos rellenos estuvieran fuera
del rango visible. Así se pudo medir el color del volumen por separado.

~~~bash
python - "$dvr" "$eta" "$check" <<'PY'
from pathlib import Path
import sys
from netCDF4 import Dataset
import numpy as np
import yaml

recipe, eta, check = map(Path, sys.argv[1:])
with Dataset(eta) as source, Dataset(check / 'pv_probe.nc', 'w') as probe:
    probe.setncatts({key: source.getncattr(key) for key in ('forecast_date', 'center', 'model')})
    coords = {'time': source['time'][:4], 'lev': np.array([700, 500, 400, 350, 300, 250, 200, 100, 50]),
              'latitude': source['latitude'][::3], 'longitude': source['longitude'][::3]}
    for name, values in coords.items():
        probe.createDimension(name, len(values))
        coordinate = probe.createVariable(name, source[name].dtype, (name,))
        coordinate.setncatts({key: source[name].getncattr(key) for key in source[name].ncattrs()})
        coordinate[:] = values
    field = probe.createVariable('pv_probe', 'f4', tuple(coords))
    field.units = 'PVU'
    for index, value in enumerate((-1.9, -2, -10, -11)):
        field[index] = value
        field[index, coords['lev'] == 100] = 0

config = yaml.safe_load(recipe.read_text())
volume = next(actor for actor in config['actors'] if actor['type'] == 'volume')
section = next(actor for actor in config['actors'] if actor['type'] == 'horizontal_section')
volume['field'] = {'name': 'pv_probe'}
section['pressure_hpa'] = 100
section['layers'] = [layer for layer in section['layers'] if layer['type'] == 'filled_contours']
section['layers'][0].update(field=volume['field'], value_scale=1.0)
config['name'] = 'dana_dvr_threshold_check'
config['actors'] = [volume, section]
config.pop('data_preparation')
config['output']['directory'] = str(check / 'probe')
(check / 'probe.yaml').write_text(yaml.safe_dump(config, sort_keys=False))
PY

python "$launcher" --config "$check/probe.yaml" --netcdf "$check/pv_probe.nc" \
  --frame-hour 18 --keep-temporal
python - <<'PY'
from pathlib import Path
import numpy as np
from PIL import Image

runtime = Path('.runtime/20260620_00Z__dana_dvr_threshold_check__south_america__ncep-eta__met3d')
area = np.s_[170:920, 350:1550, :]
frames = sorted((runtime / 'frames').glob('frame-*.png'))
images = [np.asarray(Image.open(path).convert('RGB'))[area] for path in frames]
for value, image in zip((-1.9, -2, -10, -11), images):
    transparent = np.all(image == [44, 53, 57], axis=-1).sum()
    changed = np.any(image != images[0], axis=-1).sum()
    print(value, 'píxeles de fondo', transparent, 'píxeles distintos de -1.9', changed)
assert np.any(images[1] != images[0])
np.testing.assert_array_equal(images[2], images[3])
PY
~~~

A −1.9 PVU no se dibujó volumen. En el área central, 896203 de 900000
píxeles conservaron el fondo y los restantes correspondieron a elementos
de la sección. A −2 PVU el volumen sí se dibujó y cambió 894552 píxeles.
Las imágenes de −10 y −11 PVU fueron idénticas en esa área. En los NetCDF
reales los límites se tradujeron a −1 × 10⁻⁵ y −2 × 10⁻⁶ en unidades SI.

Se comprobó el rechazo de una referencia ausente, un umbral fuera del
intervalo, un paso de rayo nulo y una opacidad superior a 1.
