# Comprobaciones provisionales de Nubosidad en Met.3D

Se usó GFS del 16 de agosto de 2026 a las 00 UTC para verificar la composición
y generar el producto. GFS del 20 de junio de 2026 a las 00 UTC se usó para
comprobar el corte de una corrida que llega a +240 h. Se ejecutó desde la raíz
del proyecto en el ambiente `metvis3d`, con Met.3D 2.0.0b12.dev2/Nov26, Xvfb,
GLX y Mesa llvmpipe.

## Captura, apertura y selección de plazos

```bash
conda activate metvis3d
export QT_QPA_PLATFORM=xcb LP_NUM_THREADS=8
launcher=scripts/run_met3d_animation.py
recipe=config/met3d/animations/clouds_reimplementation.yaml
main=data/standardized/ncep-gfs_20260816_00Z.nc
long=data/standardized/ncep-gfs_20260620_00Z.nc
out=outputs/tmp_reimplentation
name=20260816_00Z__clouds__south_america__ncep-gfs__met3d
work=".runtime/$name"
long_work=.runtime/20260620_00Z__clouds__south_america__ncep-gfs__met3d
check=$(mktemp -d)

python "$launcher" --config "$recipe" --netcdf "$main" --frame-hour 60 --keep-temporal
# Ejecutar --open en una sesión gráfica para revisar la ventana.
python "$launcher" --config "$recipe" --netcdf "$long" --open --keep-temporal
# Cerrar la ventana de Met.3D y elegir «No» al guardar la sesión de prueba.
sed "s|directory: outputs/tmp_reimplentation|directory: $check/cutoff|" "$recipe" > "$check/cutoff.yaml"
status=0
python "$launcher" --config "$check/cutoff.yaml" --netcdf "$long" --frame-hour 123 || status=$?
test "$status" -eq 1
```

La captura de +60 h comprobó 21 PNG de +0 a +60 h y entregó el del 18 de
agosto a las 12 UTC. En junio, `--open` mostró a +0 h el relieve, las barbas,
el DVR, las dos leyendas y el rótulo de acumulación fechado el 20 de junio.
Se cerró la ventana en Xvfb con `WM_DELETE_WINDOW` y se eligió «No» en el cuadro
de guardado. El lanzador esperó el cierre. El NetCDF de junio conservó los
41 plazos de +0 a +120 h y la solicitud de +123 h devolvió 1 con el mensaje
«el plazo +123 h no está en la selección nativa».

El dominio de escena conserva los límites del flujo anterior, de −130° a
−10° de longitud y de −60° a 30° de latitud. La malla de agosto empieza
en −56° de latitud y se conservó completa. La posición y los ejes de la cámara
fija se redondearon a cuatro decimales.

## Comparación de la composición a +60 h

```bash
legacy=outputs/met3d/clouds/ncep-gfs/clouds_ncep-gfs_20260816_00Z
cmp config/met3d/animations/south_america_clouds.yaml "$legacy.configuration.yaml"
ffprobe -v error -select_streams v:0 -show_entries stream=width,height,r_frame_rate,nb_frames \
  -of compact=p=0 "$legacy.mp4"
ffmpeg -v error -i "$legacy.mp4" -vf 'select=eq(n\,20)' -frames:v 1 -update 1 "$check/legacy60.png"
ffmpeg -v error -i "$legacy.mp4" -frames:v 1 -update 1 "$check/legacy0.png"
```

Se comparó el fotograma 21 del MP4 anterior, cuya copia de configuración
coincide byte a byte con el YAML vigente. El PNG histórico de +60 h tiene
otro encuadre, otra paleta y omite las barbas, por lo que se excluyó de la
comparación.

La franja verde a roja de precipitación y sus máximos aparecen en la misma
zona junto al relieve. Coinciden la distribución del volumen gris, las
barbas azules a 925 hPa, las dos leyendas y el rótulo del acumulado. En el PNG
nuevo se distinguen mejor algunos bordes de barbas y líneas, y hay diferencias
locales de intensidad en las nubes y de posición en los bordes. La diferencia
absoluta media es de 3,85 sobre 255 por canal RGB entre el cuadro H.264
decodificado y el PNG de la cámara redondeada. A +0 h se ve el mapa del relieve
sin el tinte azul de los acumulados bajos, igual que en el primer fotograma
del MP4 anterior.
[Comparación a +60 h](../../outputs/tmp_reimplentation/20260818_1200Z__clouds__gfs__comparacion.png)
[PNG nuevo a +60 h](../../outputs/tmp_reimplentation/20260816_00Z__clouds__south_america__ncep-gfs__met3d_frame_20260818_1200Z.png)

## Acumulado, malla y máscara bajo superficie

Se cotejaron todos los valores válidos y todas las máscaras en los 41 plazos
de cada temporal. El acumulado y la presión superficial coincidieron con
el original, incluido el NoData en toda la lluvia de +0 h. La salida conserva
`apcpsfc` en kg/m² y con `statistical_process=acc`. El pseudocolor nativo
usa los valores del campo directamente sobre `pressfc` y la leyenda los
expresa en mm, de 10 a 200, con rainbow, alfa 0,4 y saturación por debajo y
por encima del rango. El viento se seleccionó en el nivel exacto de 925 hPa.

| Corrida GFS | APCP válido a +60 h | Celdas adicionales bajo superficie por campo 3D | Celdas adicionales por componente a 925 hPa |
|---|---:|---:|---:|
| 20260816_00Z | 165 945 | 2 921 271 | 244 424 |
| 20260620_00Z | 173 641 | 3 212 605 | 249 401 |

```bash
for case in agosto junio; do
  if [ "$case" = agosto ]; then source="$main"; result="$work"; else source="$long"; result="$long_work"; fi
  python - "$source" "$result/visualization.nc" <<'PY'
import sys
from netCDF4 import Dataset
import numpy as np

with Dataset(sys.argv[1]) as source, Dataset(sys.argv[2]) as result:
    fields = ("pressfc", "apcpsfc", "tcdcprs", "ugrdprs", "vgrdprs")
    coordinates = ("time", "lev", "latitude", "longitude")
    assert set(result.variables) == set(coordinates + fields)
    assert result.visualization_complete == 1
    np.testing.assert_array_equal(result["time"][:], np.arange(0, 121, 3))
    np.testing.assert_array_equal(result["time"][:], source["time"][:41])
    for name in coordinates[1:]:
        np.testing.assert_array_equal(result[name][:], source[name][:])
    assert result["apcpsfc"].units == "kg/m^2"
    assert result["apcpsfc"].statistical_process == "acc"
    assert result["apcpsfc"][0].count() == 0
    levels_pa = source["lev"][:].astype(float)[:, None, None] * 100
    level_925 = np.flatnonzero(source["lev"][:] == 925).item()
    volume = dict.fromkeys(fields[2:], 0)
    wind_925 = dict.fromkeys(fields[3:], 0)
    for index in range(41):
        surface = np.ma.masked_invalid(source["pressfc"][index])
        below = ((levels_pa > surface.filled(np.nan)[None]) |
                 np.ma.getmaskarray(surface)[None])
        for field in fields:
            original = np.ma.masked_invalid(source[field][index])
            expected = original
            if field in volume:
                added = below & ~np.ma.getmaskarray(original)
                volume[field] += np.count_nonzero(added)
                if field in wind_925:
                    wind_925[field] += np.count_nonzero(added[level_925])
                expected = np.ma.masked_where(below, original)
            assert result[field].missing_value == result[field]._FillValue
            actual = result[field][index]
            np.testing.assert_array_equal(np.ma.getmaskarray(actual), np.ma.getmaskarray(expected))
            np.testing.assert_array_equal(actual.compressed(), expected.compressed())
    print(source["time"][-1], result["apcpsfc"][20].count(), volume, wind_925)
PY
done
```

## Transparencia y opacidad del DVR

La transferencia nativa conserva dos nodos del mismo gris sRGB
`[232, 232, 232]`, con alfa 0 a 20 % y 0,18 a 100 %. El color queda
transparente por debajo de 20 %. La sonda usó el actor de volumen de la receta
y puso 0, 20, 60 y 100 % en un nivel isobárico de cuatro plazos de prueba.
Los PNG de 0 y 20 % fueron idénticos. Frente a 0 %, cambiaron 66 599 píxeles
a 60 % y 133 436 a 100 %, con aumento de intensidad.

```bash
python - "$recipe" "$main" "$check" <<'PY'
from pathlib import Path
import sys
from netCDF4 import Dataset
import numpy as np
import yaml

recipe, source, check = map(Path, sys.argv[1:])
animation = yaml.safe_load(recipe.read_text())
animation["name"] = "clouds_opacity_check"
animation["domain"] = "intersection"
animation["actors"] = [a for a in animation["actors"] if a["type"] == "volume"]
animation.pop("data_preparation")
animation["output"]["directory"] = str(check)
(check / "probe.yaml").write_text(yaml.safe_dump(animation, sort_keys=False))
with Dataset(source) as ds, Dataset(check / "opacity.nc", "w") as probe:
    probe.setncatts({k: ds.getncattr(k) for k in ("center", "model", "forecast_date")})
    for name, selection in {"time": slice(4), "lev": slice(None),
                            "latitude": slice(96, 169, 4), "longitude": slice(112, 193, 4)}.items():
        original = ds[name]
        values = original[selection]
        probe.createDimension(name, len(values))
        coordinate = probe.createVariable(name, original.dtype, original.dimensions)
        coordinate.setncatts({k: original.getncattr(k) for k in original.ncattrs() if k != "_FillValue"})
        coordinate[:] = values
    cloud = probe.createVariable("tcdcprs", "f4", ds["tcdcprs"].dimensions)
    cloud.units = ds["tcdcprs"].units
    cloud[:] = 0
    level = np.flatnonzero(probe["lev"][:] == 700).item()
    for index, cover in enumerate((0, 20, 60, 100)):
        cloud[index, level] = cover
PY
python "$launcher" --config "$check/probe.yaml" --netcdf "$check/opacity.nc" --frame-hour 9 --keep-temporal
probe_work=.runtime/20260816_00Z__clouds_opacity_check__south_america__ncep-gfs__met3d
rg 'extend_below_min|[a-z]+_value=|alphaNode' "$probe_work/01_colourbar_1.actor.conf"
python - "$probe_work" <<'PY'
from pathlib import Path
import sys
import numpy as np
from PIL import Image

frames = sorted((Path(sys.argv[1]) / "frames").glob("frame-*.png"))
images = [np.asarray(Image.open(frame).convert("RGB")) for frame in frames]
assert len(images) == 4
np.testing.assert_array_equal(images[0], images[1])
counts = [np.any(image != images[0], axis=-1).sum() for image in images]
sums = [image.sum() for image in images]
assert 0 < counts[2] < counts[3] and sums[0] < sums[2] < sums[3]
print(counts)
PY
```

## Render, miniatura, regresión y limpieza

```bash
python "$launcher" --config "$recipe" --netcdf "$main" --render --reuse-temporal
test ! -e "$work"
ffprobe -v error -select_streams v:0 -count_frames \
  -show_entries stream=codec_name,width,height,pix_fmt,avg_frame_rate,nb_read_frames \
  -of compact=p=0 "$out/$name.mp4"
ffmpeg -v error -i "$out/$name.mp4" -frames:v 1 -q:v 2 -update 1 "$check/first.jpg"
cmp "$out/$name.jpg" "$check/first.jpg"
```

El render de agosto reutilizó el NetCDF de visualización tras validar el
origen, la selección, la malla y las máscaras. Capturó 41 fotogramas de +0 a
+120 h y entregó un MP4 H.264 de 1920 × 1080 a 6 fps con píxeles YUV420p.
El PNG de +60 h del render coincidió byte a byte con la captura independiente.
La miniatura coincidió byte a byte con el primer fotograma extraído del MP4
con FFmpeg. El lanzador eliminó la carpeta de trabajo de agosto al terminar.
[MP4](../../outputs/tmp_reimplentation/20260816_00Z__clouds__south_america__ncep-gfs__met3d.mp4)
[Miniatura](../../outputs/tmp_reimplentation/20260816_00Z__clouds__south_america__ncep-gfs__met3d.jpg)

Para comprobar las plantillas compartidas de topografía y transferencia se
capturó DANA DVR con ETA del 20 de junio a +0 h antes y después del cambio.
Los PNG coincidieron byte a byte. Su SHA-256 fue
`51a67d069ceecb34150af155f7c5d3f030af0c62e33c4fcb672d06549c234bc9`.
[Captura de regresión](../../outputs/tmp_reimplentation/20260620_00Z__dana_dvr__south_america__ncep-eta__met3d_regresion_nubosidad.png)

```bash
mkdir "$check/before"
git archive 51c10e9 src/animation scripts/run_met3d_animation.py config/met3d | tar -x -C "$check/before"
eta=data/standardized/ncep-eta_20260620_00Z.nc
dana_cfg=config/met3d/animations/dana_dvr_reimplementation.yaml
dana=20260620_00Z__dana_dvr__south_america__ncep-eta__met3d
sed "s|directory: outputs/tmp_reimplentation|directory: $check/baseline|" "$dana_cfg" > "$check/dana.yaml"
sed "s|directory: outputs/tmp_reimplentation|directory: $check/after|" "$dana_cfg" > "$check/dana-after.yaml"
python "$check/before/$launcher" --config "$check/dana.yaml" --netcdf "$eta" --frame-hour 0
python "$launcher" --config "$check/dana-after.yaml" --netcdf "$eta" --frame-hour 0
cmp "$check/baseline/${dana}_frame_20260620_0000Z.png" "$check/after/${dana}_frame_20260620_0000Z.png"
cp "$check/after/${dana}_frame_20260620_0000Z.png" "$out/${dana}_regresion_nubosidad.png"
rm -r -- "$long_work" "$probe_work" "$check"
```

Se retiraron los NetCDF, sesiones, diagnósticos y fotogramas intermedios de
las pruebas. Se conservaron los productos y las capturas de comparación y
regresión en `outputs/tmp_reimplentation`.

## Fallos comprobados y mejoras opcionales

- El primer intento en el entorno restringido falló al iniciar Xvfb por
  falta de acceso a los sockets locales X11. Se conservó el temporal ya
  preparado. Con acceso a X11, se repitió la captura de agosto con
  `--frame-hour 60 --reuse-temporal --keep-temporal` y se completó.
- `--frame-hour 123` en junio se rechazó como se esperaba. Es el primer plazo
  nativo fuera del intervalo configurado.
- Queda como mejora opcional revisar el encuadre en una receta distinta si se
  quiere ver la escena completa. El producto provisional mantiene el encuadre
  fijo del flujo vigente, que recorta parte del marco y sus rótulos.

## Variante de precipitación por bandas sobre el relieve

`clouds_contours.yaml` usa la cámara vigente de Nubosidad y proyecta
el acumulado original de `apcpsfc` sobre la malla de `pressfc` con el
actor `surface_filled_contours`. La paleta de 120 h tiene 21 bandas de
color, transparencia por debajo de 1 mm y una última banda desde 300 mm.
La leyenda muestra las 21 muestras de color y 10 límites rotulados.

```bash
conda activate metvis3d
export LP_NUM_THREADS=7
python scripts/run_met3d_animation.py \
  --config config/met3d/animations/clouds_contours.yaml \
  --netcdf data/standardized/ncep-gfs_20260816_00Z.nc --frame-hour 60 --keep-temporal
```

Los valores y las máscaras de `apcpsfc` coincidieron con el NetCDF de
origen en los 41 plazos preparados. A +0 h, el relieve apareció sin relleno
de lluvia. Se comprobaron los 21 límites y sus vecinos float32, con la
pertenencia `[Li, Ls)` y el extremo de 300 mm incluido en la última banda.
En la captura de +60 h, las bandas de lluvia siguen el relieve y el mapa
queda visible en las áreas por debajo de 1 mm. Se entregó el PNG de
1920 × 1080 y se retiraron los temporales de la captura.
[Nubosidad por bandas a +60 h](../../outputs/tmp_reimplentation/20260816_00Z__clouds_contours__south_america__ncep-gfs__met3d_frame_20260818_1200Z.png)

La captura de Anticiclones con IFS a +12 h coincidió byte a byte con su
referencia previa al ajuste de las plantillas.
[Regresión del actor de contornos](../../outputs/tmp_reimplentation/20260903_00Z__anticyclones__south_america__ecmwf-ifs__met3d_regresion_clouds_contours.png)
