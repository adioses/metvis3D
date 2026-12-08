# Comprobaciones provisionales del jet en Met.3D

Se usó el ambiente activo del proyecto y los NetCDF de GFS, WRF y ETA de la
corrida 2026-08-16 00 UTC. La ventana identificó la versión
2.0.0b12.dev2/Nov26 de Met.3D. Las pruebas gráficas usaron Xvfb con GLX y Mesa
llvmpipe. En escritorio, la apertura requiere una sesión gráfica activa.
El render y la captura por plazo requieren OpenGL y pueden usar Xvfb cuando
DISPLAY no está definido. Los rechazos de CLI y la inspección de MP4 y JPG se
pueden comprobar sin sesión gráfica.

## Preparación de las copias de desarrollo

~~~bash
conda activate metvis3d
prototype=config/met3d/animations/south_america_jet_reimplementation.yaml
dev=outputs/met3d_reimplementation_dev
mkdir -p "$dev"

python - "$prototype" "$dev" <<'PY'
from pathlib import Path
import sys
import yaml

prototype, dev = map(Path, sys.argv[1:])
for name in ('adaptive', 'fixed', 'no_thumbnail', 'bad_codec'):
    config = yaml.safe_load(prototype.read_text())
    config['output']['directory'] = str(dev / name)
    if name == 'fixed':
        config['domain'] = 'scene'
        config['camera']['framing'] = 'fixed'
    if name == 'no_thumbnail':
        config['output']['thumbnail'] = False
    if name == 'bad_codec':
        config['output']['video_codec'] = 'codec_inexistente_met3d'
    (dev / f'{name}.yaml').write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True))
PY

gfs=data/standardized/ncep-gfs_20260816_00Z.nc
wrf=data/standardized/ncep-wrf_20260816_00Z.nc
eta=data/standardized/ncep-eta_20260816_00Z.nc
launcher=scripts/run_met3d_animation.py
~~~

## Apertura, encuadre y captura por plazo

~~~bash
python "$launcher" --config "$dev/adaptive.yaml" --netcdf "$wrf" --open

env -u DISPLAY python "$launcher" --config "$dev/adaptive.yaml" --netcdf "$gfs" --frame-hour 6
env -u DISPLAY python "$launcher" --config "$dev/adaptive.yaml" --netcdf "$wrf" --frame-hour 6
env -u DISPLAY python "$launcher" --config "$dev/adaptive.yaml" --netcdf "$eta" --frame-hour 0 --keep-temporal

env -u DISPLAY python "$launcher" --config "$dev/fixed.yaml" --netcdf "$gfs" --frame-hour 6 --keep-temporal
env -u DISPLAY python "$launcher" --config "$dev/fixed.yaml" --netcdf "$wrf" --frame-hour 6 --keep-temporal
~~~

- La ventana de WRF abrió con los cinco actores, el tiempo inicial 00 UTC y un
  paso de seis horas. El lanzador esperó el cierre normal y limpió su
  ejecución al seleccionar «No» en el diálogo nativo de guardado.
- Las capturas adaptables fueron PNG de 1920 × 1080. GFS aplicó los límites
  O −130°, S −56°, E −10°, N 30°. WRF usó O −113.6943°, S −54.9673°,
  E −34.1057°, N 12.7466°. ETA usó O −116°, S −54°, E −34°, N 14°.
  El mapa, el volumen de presión y la isosuperficie quedaron dentro del
  encuadre en las tres capturas. GFS y WRF se revisaron en +6 h y ETA en +0 h.
- Para +6 h, el batch de Met.3D capturó primero la secuencia nativa desde
  el inicio de corrida en .runtime. GFS tomó los plazos +0, +3 y +6 h.
  WRF tomó +0 y +6 h. Al repetir la prueba de WRF con output.directory
  apuntando a una carpeta vacía, se entregó allí únicamente el PNG de
  +6 h de 1920 × 1080. Se limpió la ejecución y se conservaron los
  temporales de ejecuciones anteriores.
- Las sesiones fijas de GFS y WRF produjeron las mismas claves de cámara y
  caja horizontal. Se compararon las líneas de MCamera y horizontal2DCoords
  de ambos archivos animation.session.config con cmp.

### NoData de ETA

En el ETA original se observaron paredes oscuras en los bordes de la malla.
En +0 h, NetCDF4 reconoció 2443 puntos de presión superficial con el relleno
implícito 9.96921e+36. Se hizo una comparación con una copia de diagnóstico.
Se agregó únicamente el atributo missing_value a pressfc, ugrdprs y vgrdprs.
Las paredes desaparecieron con la misma cámara y la misma caja. El motor
del jet sigue leyendo directamente el NetCDF estandarizado original.
La calidad visual de ETA depende de declarar ese NoData explícitamente en el
NetCDF de entrada.

~~~bash
python - "$dev" "$eta" <<'PY'
from pathlib import Path
from shutil import copy2
import sys
from netCDF4 import Dataset
import yaml

dev, source = map(Path, sys.argv[1:])
probe = dev / 'eta_missing_value_probe.nc'
copy2(source, probe)
with Dataset(probe, 'r+') as dataset:
    for name in ('pressfc', 'ugrdprs', 'vgrdprs'):
        field = dataset[name]
        field.setncattr('missing_value', field.get_fill_value())

config = yaml.safe_load((dev / 'adaptive.yaml').read_text())
config['output']['directory'] = str(dev / 'eta_missing_value_probe')
(dev / 'eta_missing_value_probe.yaml').write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True))
PY

env -u DISPLAY python "$launcher" --config "$dev/eta_missing_value_probe.yaml" \
  --netcdf "$dev/eta_missing_value_probe.nc" --frame-hour 0
~~~

## Render, entrega y diagnóstico

~~~bash
env -u DISPLAY python "$launcher" --config "$dev/adaptive.yaml" --netcdf "$eta" --render --keep-temporal
env -u DISPLAY python "$launcher" --config "$dev/no_thumbnail.yaml" --netcdf "$wrf" --render
env -u DISPLAY python "$launcher" --config "$dev/bad_codec.yaml" --netcdf "$eta" --render

python "$launcher" --config "$dev/adaptive.yaml" --netcdf "$eta" --render --reuse-temporal
python "$launcher" --config "$dev/adaptive.yaml" --netcdf "$eta" --frame-hour 5
python "$launcher" --config "$dev/adaptive.yaml" --netcdf "$eta" --open --render
python "$launcher" --config "$dev/no-such-config.yaml" --netcdf "$eta" --render
python scripts/run_met3d_jet.py --help
~~~

| Comprobación | Resultado |
|---|---|
| ETA con miniatura | MP4 y JPG entregados en desarrollo. FFprobe confirmó H.264, 1920 × 1080, yuv420p, 10 fps, 21 fotogramas y 2,1 s. Se conservaron la sesión, los PNG y los productos en preparación. |
| WRF con thumbnail desactivado | La carpeta de prueba recibió el MP4. FFprobe confirmó 21 fotogramas y 2,1 s con las mismas características de video. Se limpió la ejecución. |
| Códec inexistente | Código 1. El log en la carpeta configurada identifica la codificación y conserva el mensaje «Unknown encoder» de FFmpeg. El runtime conservó los 21 PNG y la sesión. La carpeta de salida sólo recibió el log. |
| Reutilización con el jet | Código 1. El diagnóstico identifica que la receta usa el NetCDF estandarizado y carece de un NetCDF de visualización reutilizable. |
| Plazo +5 h de ETA | Código 1. El diagnóstico indica la corrida, el archivo y el plazo ausente. |
| Dos modos a la vez | Código 2 del lanzador. |
| YAML inexistente | Código 1 y diagnóstico en terminal durante la lectura del YAML. |
| Lanzador anterior | La ayuda sigue disponible con código 0. |

El YAML provisional también se ejecutó dos veces con GFS para comprobar la
entrega al destino indicado y el reemplazo de un video completo. La carpeta
recibió primero el JPG y luego el MP4. Cambió el inodo del MP4 final tras la
segunda ejecución. Los temporales de ambas ejecuciones se limpiaron.

~~~bash
env -u DISPLAY python "$launcher" --config "$prototype" --netcdf "$gfs" --render
video=outputs/tmp_reimplentation/20260816_00Z__jet__south_america__ncep-gfs__met3d
stat -c '%i %s %n' "$video.mp4"
env -u DISPLAY python "$launcher" --config "$prototype" --netcdf "$gfs" --render
stat -c '%i %s %n' "$video.mp4"

ffprobe -v error -select_streams v:0 -count_frames \
  -show_entries stream=codec_name,width,height,pix_fmt,avg_frame_rate,nb_read_frames,duration \
  -of compact=p=0 "$video.mp4"
ffmpeg -v error -i "$video.mp4" -frames:v 1 -q:v 2 -update 1 "$dev/first-frame-gfs.jpg"
cmp "$video.jpg" "$dev/first-frame-gfs.jpg"
~~~

FFprobe confirmó 41 fotogramas H.264 a 1920 × 1080 y 10 fps, con una duración
de 4,1 s. La miniatura entregada fue idéntica en bytes al JPG extraído del
primer fotograma del MP4.
