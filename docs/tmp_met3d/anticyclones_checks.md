# Comprobaciones provisionales de Anticiclones en Met.3D

Se probó la composición de PRNM y barbas a 925 hPa con IFS del 3 de septiembre
de 2026 a las 00 UTC. GFS del 20 de junio de 2026 a las 00 UTC se usó para
comprobar la asignación de `prmslmsl` y el recorte de plazos. El entorno fue
`metvis3d`, con Met.3D 2.0.0b12.dev2/Nov26, Xvfb, GLX y Mesa llvmpipe. Los
comandos se ejecutan desde la raíz del proyecto. Xvfb requiere acceso a los
sockets de X11.

## Relleno e isobaras sobre la topografía

La receta vigente usa `surface_filled_contours`. El actor toma `pressfc`
para la altura de la malla y `presmsl` en IFS para las bandas y las
isobaras. En GFS resolvió `prmslmsl` y la misma geometría de `pressfc`.
En el fotograma de IFS a +12 h las bajas en el sur volvieron a verse y los
colores y las líneas siguieron el relieve. [Captura a +12 h](../../outputs/tmp_reimplentation/20260903_00Z__anticyclones__south_america__ecmwf-ifs__met3d_frame_20260903_1200Z.png)

El lanzador prepara una copia temporal del shader de topografía en los
recursos de `MET3D_HOME` para esta escena. Se verificó con Met.3D
2.0.0b12.dev2/Nov26. Si cambia el formato del shader o Met.3D informa un
error de compilación, el lanzador detiene la entrega y conserva el
diagnóstico.

```bash
conda activate metvis3d
export QT_QPA_PLATFORM=xcb LP_NUM_THREADS=5
launcher=scripts/run_met3d_animation.py
recipe=config/met3d/animations/anticyclones_reimplementation.yaml
ifs=data/standardized/ecmwf-ifs_20260903_00Z.nc
out=outputs/tmp_reimplentation
name=20260903_00Z__anticyclones__south_america__ecmwf-ifs__met3d
check=$(mktemp -d)
python "$launcher" --config "$recipe" --netcdf "$ifs" --frame-hour 12 --keep-temporal
python "$launcher" --config "$recipe" --netcdf "$ifs" --render --reuse-temporal
test ! -e ".runtime/$name"
ffprobe -v error -select_streams v:0 -count_frames \
  -show_entries stream=width,height,avg_frame_rate,nb_read_frames -of compact=p=0 "$out/$name.mp4"
ffmpeg -v error -i "$out/$name.mp4" -frames:v 1 -q:v 2 -update 1 "$check/first.jpg"
cmp "$out/$name.jpg" "$check/first.jpg"
```

El render de IFS reutilizó el NetCDF y entregó 41 fotogramas H.264 de
1920 × 1080 a 6 fps. La miniatura coincidió byte a byte con el primer
fotograma extraído por FFmpeg. Se retiraron los temporales de la
animación y de las tres sondas.

### Transparencia, NoData y líneas

La sonda usó la topografía de IFS de +0 h en ocho tiempos. Los primeros
seis contienen el vecino float32 inferior, el valor exacto y el vecino
superior para 1002 y 1020 hPa. El séptimo contiene sólo NoData y el último
cruza 1002 hPa al oeste. Frente al caso transparente, los seis primeros
PNG difirieron en 969 537, 0, 0, 0, 969 536 y 969 536 píxeles. El PNG
del NoData fue idéntico al transparente. El último fotograma difirió
en 1 440 píxeles al activar las líneas.

```bash
python - "$recipe" "$ifs" "$check" <<'PY'
from pathlib import Path
import sys
from netCDF4 import Dataset
import numpy as np
import yaml

recipe, ifs, check = map(Path, sys.argv[1:])
for case in ("probe", "no_lines", "temp"):
    config = yaml.safe_load(recipe.read_text())
    config["name"] = f"draped_{case}_check"
    config["output"]["directory"] = str(check / case)
    config.pop("data_preparation")
    config["actors"] = [actor for actor in config["actors"]
                        if actor["type"] in ("basemap", "surface_filled_contours")]
    contour = config["actors"][-1]
    if case == "no_lines":
        contour.pop("lines")
    if case == "temp":
        contour.pop("interpolation_center")
        contour.pop("value_scale")
        contour["name"] = "Temperatura a 2 m"
        contour["field"] = {"name": "tmp2m", "units": "K"}
        contour["legend"]["title"] = "T2m [K]"
        palette = check / "temp_palette.yaml"
        contour["colourmap_file"] = str(palette)
        palette.write_text(yaml.safe_dump({
            "units": "K", "intervals": "left_closed_right_open", "bands": [
                {"lower": None, "upper": 270, "hex": "#1456D2", "opacity": 0.7},
                {"lower": 270, "upper": 290, "hex": "#FFFFFF", "opacity": 0.0},
                {"lower": 290, "upper": 300, "hex": "#F2A71A", "opacity": 0.4},
                {"lower": 300, "upper": None, "hex": "#F64C00", "opacity": 0.8},
            ],
        }))
    (check / f"{case}.yaml").write_text(yaml.safe_dump(config, sort_keys=False))

values = [value for edge in map(np.float32, (100200, 102000))
          for value in (np.nextafter(edge, np.float32(-np.inf)), edge,
                        np.nextafter(edge, np.float32(np.inf)))]
with Dataset(ifs) as source, Dataset(check / "pressure_probe.nc", "w") as result:
    result.setncatts({name: source.getncattr(name) for name in ("center", "model", "forecast_date")})
    for name in ("time", "latitude", "longitude"):
        coordinate = source[name]
        data = coordinate[:8] if name == "time" else coordinate[:]
        result.createDimension(name, len(data))
        field = result.createVariable(name, coordinate.dtype, coordinate.dimensions)
        field.setncatts({key: coordinate.getncattr(key) for key in coordinate.ncattrs() if key != "_FillValue"})
        field[:] = data
    for name in ("presmsl", "pressfc"):
        field = source[name]
        copied = result.createVariable(name, "f4", field.dimensions, zlib=True, fill_value=field._FillValue)
        copied.units = field.units
    result["pressfc"][:] = source["pressfc"][0]
    for index, pressure in enumerate(values):
        result["presmsl"][index] = pressure
    result["presmsl"][6] = np.ma.masked_all(source["presmsl"].shape[1:], dtype="f4")
    result["presmsl"][7] = np.linspace(100300, 101900, len(source["longitude"]), dtype="f4")
    result["presmsl"][7, :, :80] = np.linspace(100000, 100300, 80, dtype="f4")
PY
for case in probe no_lines; do
  python "$launcher" --config "$check/$case.yaml" --netcdf "$check/pressure_probe.nc" --frame-hour 21 --keep-temporal
done
python "$launcher" --config "$check/temp.yaml" --netcdf "$ifs" --frame-hour 0

python - <<'PY'
from pathlib import Path
import numpy as np
from PIL import Image

frames = {}
for case in ("probe", "no_lines"):
    work = Path(f".runtime/20260903_00Z__draped_{case}_check__south_america__ecmwf-ifs__met3d")
    frames[case] = [np.asarray(Image.open(frame).convert("RGB"))
                    for frame in sorted((work / "frames").glob("frame-*.png"))]
images = frames["probe"]
assert len(images) == len(frames["no_lines"]) == 8
counts = [int(np.any(image != images[1], axis=-1).sum()) for image in images]
assert counts[0] and counts[4] and counts[5]
assert not any(counts[i] for i in (1, 2, 3, 6))
np.testing.assert_array_equal(images[4], images[5])
for with_lines, without_lines in zip(images[:7], frames["no_lines"][:7]):
    np.testing.assert_array_equal(with_lines, without_lines)
print(counts, np.any(images[7] != frames["no_lines"][7], axis=-1).sum())
assert np.any(images[7] != frames["no_lines"][7])
PY
```

La segunda prueba dibujó `tmp2m` en IFS a +0 h con límites de 270, 290 y
300 K, usando directamente el campo de superficie sobre la malla de
`pressfc`.

## Relleno por bandas generalizado a 1000 hPa

Registro del plano fijo previo a la proyección sobre el relieve.

La receta actual usa `type: filled_contours` y dibuja la PRNM en un plano
fijo a 1000 hPa. El relieve de `pressfc` se dibuja como actor separado.
Se conserva la composición de viento habilitada en el YAML de la corrida.

```bash
conda activate metvis3d
export QT_QPA_PLATFORM=xcb LP_NUM_THREADS=5
launcher=scripts/run_met3d_animation.py
recipe=config/met3d/animations/anticyclones_reimplementation.yaml
ifs=data/standardized/ecmwf-ifs_20260903_00Z.nc
out=outputs/tmp_reimplentation
name=20260903_00Z__anticyclones__south_america__ecmwf-ifs__met3d
work=".runtime/$name"
check=$(mktemp -d)

python "$launcher" --config "$recipe" --netcdf "$ifs" --frame-hour 12 --keep-temporal
rg 'properties\\elevation=1000.0|levels=|variableName=presmsl$' "$work"/*_filled_contours.actor.conf
find "$work" -maxdepth 1 -name '*_colour_band_*.actor.conf' | wc -l
python "$launcher" --config "$recipe" --netcdf "$ifs" --render --reuse-temporal
test ! -e "$work"
ffprobe -v error -select_streams v:0 -count_frames \
  -show_entries stream=width,height,avg_frame_rate,nb_read_frames -of compact=p=0 "$out/$name.mp4"
ffmpeg -v error -i "$out/$name.mp4" -frames:v 1 -q:v 2 -update 1 "$check/first.jpg"
cmp "$out/$name.jpg" "$check/first.jpg"
```

IFS a +12 h mostró el relieve ocultando parte de las bandas y líneas al
cruzar el plano. El render reutilizó el NetCDF y entregó 41 fotogramas
de 1920 × 1080 a 6 fps. El JPG coincidió con el primer fotograma del MP4
extraído por FFmpeg y se retiraron los temporales. [Captura a +12 h](../../outputs/tmp_reimplentation/20260903_00Z__anticyclones__south_america__ecmwf-ifs__met3d_frame_20260903_1200Z.png)

Los 17 límites de las isobaras se mantuvieron en Pa y
pasaron las 51 asignaciones float32. La prueba de render con los tres
valores vecinos de 1002 y 1020 hPa produjo respectivamente 945 178, 0, 0,
0, 945 178 y 945 178 píxeles distintos de la imagen transparente. Para
repetirla se usa la sonda de más abajo con la receta a 1000 hPa. Los
archivos de transferencia ahora se llaman `*_colour_band_*.actor.conf`
y el actor `*_filled_contours.actor.conf`. El campo auxiliar de IFS se
llama `presmsl_centered_4` con el orden de actores de la receta vigente.
La lectura de GFS volvió a resolver `prmslmsl`. La representación de las
18 bandas que consume el lanzador anterior coincidió con la de `60f5187`.

```bash
PYTHONPATH=src python - <<'PY'
from pathlib import Path
import numpy as np
import yaml
from animation.met3D.colour_bands import assign_fill_limits, read_colour_bands

path = Path("assets/colormaps/mean_sea_level_pressure.yaml")
bands = read_colour_bands(yaml.safe_load(path.read_text()), str(path))
assign_fill_limits(bands, 0.01, 100000, str(path))
for index, band in enumerate(bands[:-1]):
    edge = np.float32(band["upper"] * 100)
    values = (np.nextafter(edge, np.float32(-np.inf)), edge,
              np.nextafter(edge, np.float32(np.inf)))
    for value, expected in zip(values, (index, index + 1, index + 1)):
        plotted = value - np.float32(100000)
        actual = [i for i, band in enumerate(bands)
                  if (band["extend_below"] or band["minimum_data"] <= plotted)
                  and (band["extend_above"] or plotted <= band["maximum_data"])]
        assert actual == [expected]
PY
```

### Segundo campo de superficie

Se probó `ugrd10m` en el mismo NetCDF de IFS a +0 h mediante un nombre de
campo directo, sin conversión de unidades ni centrado. La escena dibujó
cuatro bandas con límites interiores de −2, 1 y 6 m/s y opacidades de
0,7, 0, 0,4 y 0,8. El modo leyó el NetCDF estandarizado directamente.

```bash
python - "$recipe" "$check" <<'PY'
from pathlib import Path
import sys
import yaml

recipe, check = map(Path, sys.argv[1:])
config = yaml.safe_load(recipe.read_text())
config["name"] = "filled_contours_wind_check"
config["output"]["directory"] = str(check / "wind")
config.pop("data_preparation")
config["actors"] = [actor for actor in config["actors"]
                    if actor["type"] in ("basemap", "surface_topography", "filled_contours")]
filled = config["actors"][-1]
filled.pop("interpolation_center")
filled.pop("value_scale")
filled["name"] = "Viento zonal a 10 m"
filled["field"] = {"name": "ugrd10m", "units": "m/s"}
filled["legend"]["title"] = "U10 [m/s]"
palette = check / "wind_palette.yaml"
filled["colourmap_file"] = str(palette)
palette.write_text(yaml.safe_dump({
    "units": "m/s", "intervals": "left_closed_right_open",
    "bands": [
        {"lower": None, "upper": -2, "hex": "#1456D2", "opacity": 0.7},
        {"lower": -2, "upper": 1, "hex": "#FFFFFF", "opacity": 0.0},
        {"lower": 1, "upper": 6, "hex": "#F2A71A", "opacity": 0.4},
        {"lower": 6, "upper": None, "hex": "#F64C00", "opacity": 0.8},
    ],
}))
(check / "wind.yaml").write_text(yaml.safe_dump(config, sort_keys=False))
PY
python "$launcher" --config "$check/wind.yaml" --netcdf "$ifs" --frame-hour 0
```

## Registro anterior con el plano a 950 hPa

Las rutas de actores y diagnósticos de esta sección corresponden a la
primera verificación, previa al cambio de plano y a la generalización.
La comparación histórica sigue mostrando los dos lanzadores a 950 hPa.

## IFS. Captura, comparación, apertura y video

```bash
conda activate metvis3d
export QT_QPA_PLATFORM=xcb LP_NUM_THREADS=4
launcher=scripts/run_met3d_animation.py
recipe=config/met3d/animations/anticyclones_reimplementation.yaml
ifs=data/standardized/ecmwf-ifs_20260903_00Z.nc
gfs=data/standardized/ncep-gfs_20260620_00Z.nc
eta=data/standardized/ncep-eta_20260620_00Z.nc
out=outputs/tmp_reimplentation
check=$(mktemp -d)
name=20260903_00Z__anticyclones__south_america__ecmwf-ifs__met3d
ifs_work=".runtime/$name"
old=outputs/met3d/anticyclones/ecmwf-ifs/anticyclones_ecmwf-ifs_20260903_00Z_frame_20260903_1200Z

python scripts/run_met3d_anticyclones.py --netcdf "$ifs" --frame-hour 12
python "$launcher" --config "$recipe" --netcdf "$ifs" --frame-hour 12 --keep-temporal
# Comprobar el NetCDF de IFS y sus transferencias con el bloque de la sección siguiente.

# Ejecutar con un DISPLAY activo y elegir «No» cuando se pregunte si se guarda la sesión.
python "$launcher" --config "$recipe" --netcdf "$ifs" --open --reuse-temporal --keep-temporal
python "$launcher" --config "$recipe" --netcdf "$ifs" --render --reuse-temporal
test ! -e "$ifs_work"
ffprobe -v error -select_streams v:0 -count_frames \
  -show_entries stream=codec_name,width,height,pix_fmt,avg_frame_rate,nb_read_frames,duration \
  -of compact=p=0 "$out/$name.mp4"
ffmpeg -v error -i "$out/$name.mp4" -frames:v 1 -q:v 2 -update 1 "$check/first.jpg"
cmp "$out/$name.jpg" "$check/first.jpg"
```

```bash
python - "$old.png" "$out/${name}_frame_20260903_1200Z.png" "$out" <<'PY'
from pathlib import Path
import sys
import numpy as np
from PIL import Image

old, new, out = map(Path, sys.argv[1:])
images = [Image.open(path).convert("RGB") for path in (old, new)]
assert images[0].size == images[1].size == (1920, 1080)
before, after = (np.asarray(image, dtype=np.int16) for image in images)
print("Diferencia absoluta media RGB:", np.abs(before - after).mean())
comparison = Image.new("RGB", (1920, 540))
for index, image in enumerate(images):
    comparison.paste(image.resize((960, 540), Image.Resampling.LANCZOS), (index * 960, 0))
comparison.save(out / "20260903_1200Z__anticyclones__ifs__comparacion.png")
PY
```

Ambos lanzadores exportaron el plazo +12 h con el mismo campo de PRNM, la
misma leyenda en hPa y barbas a 925 hPa. La comparación muestra el lanzador
anterior a la izquierda y el nuevo a la derecha. Se mantuvo el dominio de
escena (130° O–10° O, 60° S–30° N) y la cámara fija redondeada a cuatro
decimales. La diferencia absoluta media por canal fue de 0,651 sobre una
escala RGB de 0 a 255. [Comparación de capturas](../../outputs/tmp_reimplentation/20260903_1200Z__anticyclones__ifs__comparacion.png)

En la prueba de apertura se reutilizó el NetCDF preparado. Met.3D mostró
el mapa, el relieve, la PRNM, las barbas y la hora inicial. El lanzador
terminó con código 0 tras elegir «No» en el diálogo de cierre. Para ejecutar
en paralelo con el render se usó una copia del YAML con otro nombre de
producto y se enlazó `visualization.nc` en su carpeta de trabajo.

El render reutilizó el NetCDF de IFS y capturó los 41 tiempos nativos de +0
a +120 h. FFprobe informó H.264, 1920 × 1080, YUV 4:2:0, 6 fps y
6,833333 s. El JPG coincidió byte a byte con una extracción independiente
del primer fotograma del MP4. El lanzador eliminó la carpeta de trabajo de
IFS al terminar el render. [Video](../../outputs/tmp_reimplentation/20260903_00Z__anticyclones__south_america__ecmwf-ifs__met3d.mp4) · [Miniatura](../../outputs/tmp_reimplentation/20260903_00Z__anticyclones__south_america__ecmwf-ifs__met3d.jpg)

## GFS y comprobación de datos nativos

```bash
sed "s|directory: outputs/tmp_reimplentation|directory: $check/gfs|" "$recipe" > "$check/gfs.yaml"
gfs_work=.runtime/20260620_00Z__anticyclones__south_america__ncep-gfs__met3d
python "$launcher" --config "$check/gfs.yaml" --netcdf "$gfs" --frame-hour 120 --keep-temporal
python "$launcher" --config "$check/gfs.yaml" --netcdf "$gfs" --frame-hour 123
test "$?" -eq 1
```

GFS tiene 81 plazos de +0 a +240 h. Con `prmslmsl` se seleccionaron 41
plazos cada tres horas de +0 a +120 h y se capturó el último, válido el
25 de junio a las 00 UTC. La solicitud de +123 h terminó con código 1
en la selección de plazos. Una prueba adicional con un temporal generado
antes de añadir el campo de relleno devolvió código 1 y preservó ese
NetCDF para inspección.

El bloque siguiente se ejecuta para cada modelo antes de limpiar su carpeta.
Comprueba las coordenadas, los 41 plazos, la presión en Pa y, para cada plazo,
los valores y NoData de las dos componentes a 925 hPa. Comprueba también las
18 transferencias y visita el vecino float32 anterior, el valor exacto y el
vecino posterior de cada límite.

Las comprobaciones de los 51 valores float32 pasaron en ambos casos. La
máscara de superficie a 925 hPa abarcó 247 371 celdas sumadas en los 41
plazos de IFS y 249 401 en GFS. Los valores válidos de cada componente
coincidieron con las muestras nativas.

```bash
source="$ifs"; work="$ifs_work"; field=presmsl
# Para GFS, sustituir por source="$gfs"; work="$gfs_work"; field=prmslmsl
python - "$source" "$work" "$field" <<'PY'
from pathlib import Path
import re
import sys
from netCDF4 import Dataset
import numpy as np
import yaml

netcdf, work = map(Path, sys.argv[1:3])
pressure = sys.argv[3]
with Dataset(netcdf) as source, Dataset(work / "visualization.nc") as result:
    assert set(result.variables) == {"time", "lev", "latitude", "longitude", pressure,
                                     "pressfc", "ugrdprs", "vgrdprs", "mslp_band_pressure"}
    assert result[pressure].units == result["mslp_band_pressure"].units == "Pa"
    assert result.visualization_complete == 1
    np.testing.assert_array_equal(result["time"][:], np.arange(0, 121, 3))
    for name in ("lev", "latitude", "longitude"):
        np.testing.assert_array_equal(result[name][:], source[name][:])
    level = np.flatnonzero(source["lev"][:] == 925).item()
    masked = 0
    for index in range(len(result["time"])):
        for name in (pressure, "pressfc"):
            np.testing.assert_array_equal(np.ma.getmaskarray(result[name][index]),
                                          np.ma.getmaskarray(source[name][index]))
            np.testing.assert_array_equal(result[name][index].compressed(), source[name][index].compressed())
        np.testing.assert_array_equal(result["mslp_band_pressure"][index],
                                      result[pressure][index] - np.float32(100000))
        surface = np.ma.masked_invalid(source["pressfc"][index])
        below = (92500 > surface.filled(np.nan)) | np.ma.getmaskarray(surface)
        masked += np.count_nonzero(below)
        for wind in ("ugrdprs", "vgrdprs"):
            expected = np.ma.masked_where(below, np.ma.masked_invalid(source[wind][index, level]))
            actual = result[wind][index, level]
            np.testing.assert_array_equal(np.ma.getmaskarray(actual), np.ma.getmaskarray(expected))
            np.testing.assert_array_equal(actual.compressed(), expected.compressed())
    print(pressure, float(source["time"][-1]), len(result["time"]), masked)

palette = yaml.safe_load(Path("assets/colormaps/mean_sea_level_pressure.yaml").read_text())["bands"]
bands = sorted(work.glob("*_pressure_band_*.actor.conf"))
assert len(bands) == 18
limits = []
for band, path in zip(palette, bands):
    config = path.read_text()
    lo, hi = [np.float32(re.search(r"properties\\%s_value=(.*)" % key, config)[1])
              for key in ("min", "max")]
    assert float(re.search(r"alphaNode\\1\\alpha=(.*)", config)[1]) == band["opacity"]
    limits.append((lo, hi, "properties\\extend_below_min=true" in config,
                    "properties\\extend_above_max=true" in config))
boundaries = [band["upper"] * 100 for band in palette[:-1]]
for index, edge in enumerate(boundaries):
    exact = np.float32(edge)
    values = (np.nextafter(exact, np.float32(-np.inf)), exact,
              np.nextafter(exact, np.float32(np.inf)))
    for value, expected in zip(values, (index, index + 1, index + 1)):
        plotted = value - np.float32(100000)
        assert [i for i, (lo, hi, left, right) in enumerate(limits)
                if (left or lo <= plotted) and (right or plotted <= hi)] == [expected]
actor, = work.glob("*mean_sea_level_pressure.actor.conf")
assert 'levels="' + ", ".join(map(str, boundaries)) + '"' in actor.read_text()
assert f"variableName={pressure}" in actor.read_text()
assert r"properties\elevation=950.0" in actor.read_text()
section, = work.glob("*horizontal_section.actor.conf")
assert r"properties\elevation=925.0" in section.read_text()
print("18 transferencias, 17 isobaras, 51 comprobaciones float32")
PY
```

## Render en los límites de la transparencia y partículas opcionales

La interpolación en pantalla de Met.3D podía desplazar un valor constante
cercano a 100 000 Pa por uno o más pasos float32. El relleno recibe una copia
en Pa centrada en 100 000 Pa. Cada transición gráfica queda entre el límite
nativo y el float32 anterior. Así se conserva la clasificación en la malla
nativa. Las isobaras se calculan con la PRNM original y sus 17 límites en Pa.

La sonda usa seis campos constantes en la malla de IFS, con barbas y sin el
rótulo de tiempo para poder comparar los PNG completos. Se probaron 1002 y
1020 hPa con sus vecinos. El render fue idéntico para 1002 hPa exactos, su
vecino superior y el vecino inferior de 1020 hPa. En el vecino inferior de
1002 hPa hubo relleno. En 1020 hPa exactos y su vecino superior hubo relleno
y las dos imágenes coincidieron. Cada caso con relleno difirió del
transparente en 947 623 píxeles.

```bash
python - "$recipe" "$ifs" "$check" <<'PY'
from pathlib import Path
import sys
from netCDF4 import Dataset
import numpy as np
import yaml

recipe, ifs, check = map(Path, sys.argv[1:])
for case in ("probe", "particles"):
    config = yaml.safe_load(recipe.read_text())
    config["name"] += f"_{case}_check"
    config["output"]["directory"] = str(check / case)
    if case == "probe":
        config["actors"] = [actor for actor in config["actors"]
                            if actor["type"] not in ("valid_time", "wind_particles")]
    else:
        for actor in config["actors"]:
            if actor["type"] in ("horizontal_section", "wind_particles"):
                actor["enabled"] = actor["type"] == "wind_particles"
    (check / f"{case}.yaml").write_text(yaml.safe_dump(config, sort_keys=False))

values = [value for edge in map(np.float32, (100200, 102000))
          for value in (np.nextafter(edge, np.float32(-np.inf)), edge,
                        np.nextafter(edge, np.float32(np.inf)))]
with Dataset(ifs) as source, Dataset(check / "pressure_probe.nc", "w") as result:
    result.setncatts({name: source.getncattr(name) for name in ("center", "model", "forecast_date")})
    for name in ("time", "lev", "latitude", "longitude"):
        coordinate = source[name]
        data = coordinate[:len(values)] if name == "time" else coordinate[:]
        result.createDimension(name, len(data))
        field = result.createVariable(name, coordinate.dtype, coordinate.dimensions)
        field.setncatts({key: coordinate.getncattr(key) for key in coordinate.ncattrs() if key != "_FillValue"})
        field[:] = data
    for name in ("presmsl", "pressfc", "ugrdprs", "vgrdprs"):
        field = result.createVariable(name, "f4", source[name].dimensions, zlib=True)
        field.units = source[name].units
        for index, pressure in enumerate(values):
            field[index] = {"presmsl": pressure, "pressfc": 101500, "ugrdprs": 10, "vgrdprs": 5}[name]
PY
probe_work=.runtime/20260903_00Z__anticyclones_probe_check__south_america__ecmwf-ifs__met3d
particles_work=.runtime/20260903_00Z__anticyclones_particles_check__south_america__ecmwf-ifs__met3d
python "$launcher" --config "$check/probe.yaml" --netcdf "$check/pressure_probe.nc" --frame-hour 15 --keep-temporal
python "$launcher" --config "$check/particles.yaml" --netcdf "$check/pressure_probe.nc" --frame-hour 0
test "$?" -eq 1
python "$launcher" --config "$check/particles.yaml" --netcdf "$ifs" --frame-hour 6 --keep-temporal

python - "$probe_work" <<'PY'
from pathlib import Path
import sys
import numpy as np
from PIL import Image

frames = sorted((Path(sys.argv[1]) / "frames").glob("frame-*.png"))
images = [np.asarray(Image.open(frame).convert("RGB")) for frame in frames]
differences = [int(np.any(image != images[1], axis=-1).sum()) for image in images]
assert len(images) == 6 and differences[0] and not any(differences[1:4])
assert differences[4] and differences[5]
np.testing.assert_array_equal(images[4], images[5])
print(differences)
PY
```

La sonda completó la captura con las barbas y sin `vvelprs`. Al habilitar
las partículas con ese mismo archivo, falló en la lectura de la corrida
por ausencia de `vvelprs`. La captura de IFS a +6 h mostró partículas y
rastros, con viento vertical en Pa/s y siembra en los niveles nativos
925, 850 y 700 hPa. La variante usa color fijo y quedó desactivada en la
receta principal.

## Regresión y limpieza

```bash
sed "s|directory: outputs/tmp_reimplentation|directory: $check/dana|" \
  config/met3d/animations/dana_dvr_reimplementation.yaml > "$check/dana.yaml"
python "$launcher" --config "$check/dana.yaml" --netcdf "$eta" --frame-hour 0
dana=20260620_00Z__dana_dvr__south_america__ncep-eta__met3d
cmp "$check/dana/${dana}_frame_20260620_0000Z.png" "$out/${dana}_frame_20260620_0000Z.png"
cp "$check/dana/${dana}_frame_20260620_0000Z.png" "$out/${dana}_regresion_anticiclones.png"

# Retirar los temporales de estas comprobaciones y la referencia auxiliar del lanzador anterior.
rm -r -- "$gfs_work" "$probe_work" "$particles_work" "$check"
rm -- "$old.png"
```

El PNG de DANA DVR con ETA a +0 h coincidió byte a byte con la captura de
referencia. Ambos tienen SHA-256
`51a67d069ceecb34150af155f7c5d3f030af0c62e33c4fcb672d06549c234bc9`.

Se retiraron también la copia de apertura, los temporales creados por el
lanzador anterior y los diagnósticos de los primeros intentos en Xvfb.
Las capturas de comparación, el MP4, el JPG y la captura de regresión se
conservaron bajo `outputs/tmp_reimplentation/`.
