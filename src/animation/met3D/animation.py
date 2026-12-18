"""Flujo desde el NetCDF estandarizado hasta el producto de Met.3D."""

from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import traceback
from uuid import uuid4

from jinja2 import TemplateError
from netCDF4 import Dataset
from PIL import Image
import yaml

from .horizontal import select_section_levels
from .native import resolve_area, volume_fields, write_scene
from .netcdf import prepare_visualization_data, read_native_times, terrain_on_grid, write_forecast_window
from .streamlines import WIND_UNITS, prepare_streamlines
from .surface import prepare_surface_resources


SOFTWARE = "met3d"
RUNTIME_NAME = "{reference:%Y%m%d_%H}Z__{animation}__{scene}__{center}-{model}__{software}"


def read_run(netcdf_file: Path, actors: list[dict], *, precipitation_field: str | None = None) -> dict:
    """Lee coordenadas, tiempos e insumos requeridos por los actores."""
    with Dataset(netcdf_file, "r") as dataset:
        if missing := {"forecast_date", "center", "model"} - set(dataset.ncattrs()):
            raise ValueError(f"{netcdf_file.name}: faltan metadatos para identificar la corrida "
                             f"({', '.join(sorted(missing))}).")
        reference = datetime.fromisoformat(dataset.forecast_date)
        reference = (reference.replace(tzinfo=timezone.utc) if reference.tzinfo is None
                     else reference.astimezone(timezone.utc))
        center, model = dataset.center.strip().lower(), dataset.model.strip().lower()
        description = f"{center}-{model}, corrida {reference:%Y-%m-%d %H:%M UTC}, {netcdf_file.name}"
        visualization_fields = {}
        shading_fields = {}
        filled_contour_fields = {}
        surface_contour_fields = {}
        surface_contours = {}
        offset_fields = {}
        for index, actor in enumerate(actors, 1):
            if actor["type"] == "surface_topography":
                required_fields = [actor["field"]]
                if shading := actor.get("shading"):
                    field_name = shading["field"]
                    geometry_name = actor["field"]
                    if geometry_name not in dataset.variables:
                        raise ValueError(f"{description}: falta {geometry_name} para la topografía de {field_name}.")
                    if field_name not in dataset.variables:
                        raise ValueError(f"{description}: falta {field_name} para colorear la topografía.")
                    field = dataset[field_name]
                    if field.dimensions != ("time", "latitude", "longitude"):
                        raise ValueError(f"{description}: {field_name} requiere dimensiones de superficie para colorear la topografía.")
                    geometry = dataset[geometry_name]
                    geometry_units = getattr(geometry, "units", "")
                    if geometry.dimensions != field.dimensions or geometry_units not in ("Pa", "hPa"):
                        raise ValueError(f"{description}: {geometry_name} requiere la malla de superficie de {field_name} y unidades Pa o hPa.")
                    shading_fields[geometry_name] = {"units": geometry_units, "mask_below_surface": False}
                    if field_name != precipitation_field:
                        units = getattr(field, "units", "")
                        if "units" in shading and shading["units"] != units:
                            raise ValueError(f"{description}: {field_name} requiere unidades {shading['units']}; el NetCDF declara {units!r}.")
                        statistical_process = shading.get("statistical_process")
                        if "accumulation" in shading:
                            if shading["accumulation"] != "since_forecast_initialization" or statistical_process not in (None, "acc"):
                                raise ValueError(f"{description}: {field_name} requiere acumulación desde la inicialización con statistical_process=acc.")
                            statistical_process = "acc"
                        if statistical_process is not None and getattr(field, "statistical_process", None) != statistical_process:
                            raise ValueError(f"{description}: {field_name} requiere statistical_process={statistical_process}.")
                        shading_fields[field_name] = {"units": units, "mask_below_surface": False}
            elif actor["type"] in ("filled_contours", "surface_filled_contours"):
                name, field = actor["name"], actor["field"]
                layer_description = f"{description}, relleno {name}"
                if name in filled_contour_fields:
                    raise ValueError(f"{layer_description}: el nombre de la capa está repetido.")
                field_name = field["name"]
                if field_name not in dataset.variables:
                    raise ValueError(f"{layer_description}: falta el campo {field_name}.")
                variable = dataset[field_name]
                if field_name != precipitation_field:
                    units = field["units"]
                    if variable.dimensions != ("time", "latitude", "longitude") or getattr(variable, "units", "") != units:
                        raise ValueError(f"{layer_description}: {field_name} requiere dimensiones de superficie y unidades {units}.")
                    statistical_process = field.get("statistical_process")
                    if statistical_process is not None and getattr(variable, "statistical_process", None) != statistical_process:
                        raise ValueError(f"{layer_description}: {field_name} requiere statistical_process={statistical_process}.")
                    visualization_fields[field_name] = {"units": units, "mask_below_surface": False}
                fill_name = field_name
                if "interpolation_center" in actor:
                    fill_name = f"{field_name}_centered_{index}"
                    offset_fields[fill_name] = {"source": field_name, "offset": actor["interpolation_center"]}
                filled_contour_fields[name] = {"native": field_name, "fill": fill_name}
                if actor["type"] == "surface_filled_contours":
                    topography = actor["topography_field"]
                    if topography not in dataset.variables:
                        raise ValueError(f"{layer_description}: falta el campo de topografía {topography}.")
                    geometry = dataset[topography]
                    geometry_units = getattr(geometry, "units", "")
                    if geometry.dimensions != variable.dimensions or geometry_units not in ("Pa", "hPa"):
                        raise ValueError(f"{layer_description}: {topography} requiere la malla de superficie "
                                         f"de {field_name} y unidades Pa o hPa.")
                    visualization_fields[topography] = {"units": geometry_units, "mask_below_surface": False}
                continue
            elif actor["type"] == "surface_contours":
                name, field_name = actor["name"], actor["field"]
                if name in surface_contour_fields or field_name not in dataset.variables:
                    raise ValueError(f"{description}: hay un actor de contornos repetido ({name}) o falta {field_name}.")
                field = dataset[field_name]
                units = getattr(field, "units", "")
                output_units = actor.get("units", units)
                if (field.dimensions != ("time", "latitude", "longitude") or not units
                        or (units != output_units and (units, output_units) != ("Pa", "hPa"))):
                    raise ValueError(f"{description}: {field_name} requiere un campo de superficie y unidades compatibles con {output_units}.")
                visualization_fields[field_name] = {"units": units, "mask_below_surface": False}
                prepared_name = f"{field_name}_surface_contours_{index}"
                surface_contour_fields[name] = prepared_name
                surface_contours[prepared_name] = {"source": field_name, "units": output_units,
                                                    "scale": 1. if units == output_units else .01,
                                                    "ocean_only": actor.get("ocean_only", False)}
                continue
            elif actor["type"] == "precomputed_streamlines":
                if "lev" not in dataset.variables or getattr(dataset["lev"], "units", "") not in ("millibars", "hPa"):
                    raise ValueError(f"{description}: las corrientes requieren niveles isobáricos en hPa.")
                for key, units in WIND_UNITS.items():
                    name = actor[key]
                    dimensions = ("time", "latitude", "longitude") if key == "surface_pressure" else ("time", "lev", "latitude", "longitude")
                    if (name not in dataset.variables or dataset[name].dimensions != dimensions
                            or getattr(dataset[name], "units", "") != units):
                        raise ValueError(f"{description}: las corrientes requieren {name} con dimensiones {dimensions} y unidades {units}.")
                continue
            elif actor["type"] == "wind_particles":
                required_fields = [actor[component] for component in ("wind_u", "wind_v", "wind_omega")]
                for field, units in zip(required_fields, ("m/s", "m/s", "Pa/s")):
                    if field in dataset.variables and (
                            dataset[field].dimensions != ("time", "lev", "latitude", "longitude")
                            or getattr(dataset[field], "units", "") != units):
                        raise ValueError(f"{description}: {field} requiere dimensiones isobáricas y unidades {units} "
                                         "para las partículas.")
                    visualization_fields[field] = {"units": units, "mask_below_surface": True}
                if "lev" not in dataset.variables or getattr(dataset["lev"], "units", "") != "millibars":
                    raise ValueError(f"{description}: las partículas requieren niveles nativos en millibars.")
                for level in actor["seed_pressure_levels_hpa"]:
                    if level not in dataset["lev"][:]:
                        raise ValueError(f"{description}: falta el nivel nativo de siembra {level:g} hPa.")
            elif actor["type"] in ("isosurface", "volume"):
                fields = [definition["field"] for definition in volume_fields(actor)]
                required_fields = []
                for field in fields:
                    required_fields.extend(field["derived_from"].values() if "derived_from" in field else [field["name"]])
                if "lev" not in dataset.variables:
                    raise ValueError(f"{description}: falta la coordenada lev para el volumen {actor['name']}.")
                levels = dataset["lev"][:]
                layer = actor["pressure"]
                if layer["top_hpa"] < levels.min() or layer["bottom_hpa"] > levels.max():
                    raise ValueError(f"{description}, volumen {actor['name']}: la capa "
                                     f"{layer['bottom_hpa']:g}–{layer['top_hpa']:g} hPa excede "
                                     f"los niveles disponibles ({levels.max():g}–{levels.min():g} hPa).")
            else:
                continue
            for field_name in required_fields:
                if field_name not in dataset.variables:
                    raise ValueError(f"{description}: falta {field_name} para el actor {actor['type']}.")

        valid_times = [time.replace(tzinfo=timezone.utc) for time in read_native_times(dataset["time"])]
        longitude, latitude = dataset["longitude"][:], dataset["latitude"][:]
        return {
            "reference": reference, "center": center, "model": model, "valid_times": valid_times,
            "description": description, "visualization_fields": visualization_fields,
            "shading_fields": shading_fields,
            "filled_contour_fields": filled_contour_fields, "offset_fields": offset_fields,
            "surface_contour_fields": surface_contour_fields, "surface_contours": surface_contours,
            "area": {
                "west": float(longitude.min()), "east": float(longitude.max()),
                "south": float(latitude.min()), "north": float(latitude.max()),
            },
        }


@contextmanager
def lock_directory(directory: Path):
    """Serializa operaciones sobre una carpeta compartida entre ejecuciones."""
    descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        os.close(descriptor)


def prepare_run_data(netcdf_file: Path, runtime: Path, metadata: dict,
                     preparation: dict, reuse_temporal: bool, terrain=None,
                     terrain_file: Path | None = None, terrain_area: dict | None = None) -> Path:
    """Valida el NetCDF anterior o da nombre definitivo al nuevo después del cierre."""
    visualization_file = runtime / "visualization.nc"
    preparing = visualization_file if reuse_temporal else runtime / "visualization-preparing.nc"

    # Se prepara toda la selección nativa para compartirla entre apertura, captura y video.
    prepare_visualization_data(netcdf_file, preparing, preparation["variables"],
                               metadata["valid_times"], preparation["surface_pressure"], reuse_temporal,
                               offset_fields=preparation.get("offset_fields"),
                               precipitation=preparation.get("precipitation"),
                               surface_contours=metadata["surface_contours"], terrain=terrain,
                               terrain_file=terrain_file, terrain_area=terrain_area)
    if not reuse_temporal:
        preparing.replace(visualization_file)
    return visualization_file


def run_command(command: list[str], diagnostics: list[str], environment: dict | None = None) -> None:
    """Recoge el diagnóstico de los procesos para un eventual informe de error."""
    diagnostics.append(f"Comando: {shlex.join(command)}")
    completed = subprocess.run(command, env=environment, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, errors="replace")
    diagnostics.append(completed.stdout)
    completed.check_returncode()


def verify_frames(frames_directory: Path, valid_times: list[datetime], output: dict) -> list[Path]:
    """Comprueba un PNG legible, de la resolución pedida, por cada plazo nativo."""
    frames = sorted(frames_directory.glob("frame-FN*.png"))
    if len(frames) != len(valid_times):
        expected = ", ".join(time.strftime("%Y-%m-%dT%H%M%SZ") for time in valid_times)
        captured = ", ".join(frame.name for frame in frames) or "ninguno"
        raise RuntimeError(f"Se esperaban {len(valid_times)} fotogramas ({expected}). "
                           f"Se capturaron {len(frames)} ({captured}).")
    dimensions = output["width_px"], output["height_px"]
    for frame, valid_time in zip(frames, valid_times):
        if not frame.name.endswith(f"-{valid_time:%Y-%m-%dT%H%M%SZ}.png"):
            raise RuntimeError(f"Se esperaba el plazo {valid_time}, se capturó {frame.name}.")
        with Image.open(frame) as image:
            if image.size != dimensions:
                raise RuntimeError(f"{frame.name}: resolución {image.size}, se esperaba {dimensions}.")
            image.verify()
    return frames


def deliver_products(products: list[tuple[Path, Path]]) -> None:
    """Completa las copias en el destino antes de asignar los nombres públicos."""
    directory = products[-1][1].parent
    directory.mkdir(parents=True, exist_ok=True)
    staged_products = []
    for source, destination in products:
        staged = directory / f".met3d-{uuid4().hex}.part"
        shutil.copyfile(source, staged)
        staged_products.append((staged, destination))
    with lock_directory(directory):
        for staged, destination in staged_products:
            staged.replace(destination)


def capture_scene(runtime, netcdf_file, scene, animation, metadata, valid_times, step_seconds, mode, diagnostics):
    """Abre una sesión nativa o captura los plazos de la escena."""
    actor_files = write_scene(runtime, netcdf_file, scene, animation, metadata, valid_times,
                              step_seconds, mode != "open")
    executable = shutil.which("Met3D")
    if executable is None:
        raise RuntimeError("Met.3D no está en el PATH del ambiente activo.")
    environment = {**os.environ, "XDG_CONFIG_HOME": str(runtime / "config")}
    installed_resources = Path(executable).resolve().parent.parent / "share" / "met3d"
    if not environment.get("MET3D_BASE") and installed_resources.is_dir():
        environment["MET3D_BASE"] = str(installed_resources)
    surface_colours = runtime / "surface_colours.glsl"
    if surface_colours.is_file():
        met3d_home = Path(environment.get("MET3D_HOME") or installed_resources)
        environment["MET3D_HOME"] = str(prepare_surface_resources(met3d_home, surface_colours))
    datasets = [runtime / "dataset.dataset.conf"]
    if metadata.get("streamlines_directory") is not None:
        datasets.append(runtime / "trajectories.dataset.conf")
    command = [executable, "--datasets", ";".join(map(str, datasets)),
               "--actors", ";".join(map(str, actor_files))]
    if mode != "open":
        command.extend(["--batch", str(runtime / "batch_mode.batch.conf")])
        environment["QT_QPA_PLATFORM"] = "xcb"
        command = [
            "xvfb-run", "-a",
            "--server-args=-screen 0 1920x1080x24 +extension GLX +render -noreset",
            *command,
        ]
    print(f"Met.3D: {'apertura de la sesión' if mode == 'open' else 'captura de'} "
          f"{valid_times[0]:%Y-%m-%d %H:%M UTC}.", flush=True)
    run_command(command, diagnostics, environment)
    log = diagnostics[-1]
    if surface_colours.is_file() and re.search(r"\(ERROR\)[^\n]*surface_topography\.fx\.glsl", log):
        raise RuntimeError("Met.3D informó un error en el shader de topografía. Revise el diagnóstico.")
    if metadata.get("streamlines_directory") is not None and mode != "open":
        for valid_time in valid_times:
            if not re.search(r"Reading trajectories[^\n]*VT=" + valid_time.strftime("%Y-%m-%dT%H:%M:%S"), log):
                raise RuntimeError(f"Met.3D no cargó las corrientes de {valid_time:%Y-%m-%d %H:%M UTC}.")


def run_animation(project_root: Path, config_file: Path, netcdf_file: Path, *,
                  mode: str, frame_hour: float | None, keep_temporal: bool,
                  reuse_temporal: bool) -> int:
    """Prepara y ejecuta una animación de Met.3D y entrega el resultado solicitado."""
    config_file, netcdf_file = config_file.resolve(), netcdf_file.resolve()
    stage = "lectura del YAML de animación"
    output_directory = None
    runtime = None
    runtime_lock = None
    video_name = f"{config_file.stem}_{netcdf_file.stem}.mp4"
    diagnostics = []

    try:
        # La carpeta de video también recibe el diagnóstico cuando ya se conoce.
        animation = yaml.safe_load(config_file.read_text(encoding="utf-8"))
        output = animation["output"]
        output_directory = (project_root / output["directory"]).resolve()
        animation["actors"] = [actor for actor in animation["actors"] if actor.get("enabled", True)]
        for actor in animation["actors"]:
            if actor["type"] in ("filled_contours", "surface_filled_contours"):
                actor["colourmap_file"] = project_root / actor["colourmap_file"]
        stage = "lectura del YAML de escena"
        scene_file = project_root / animation["scene"]
        scene = yaml.safe_load(scene_file.read_text(encoding="utf-8"))
        scene["appearance"].update(animation.get("appearance", {}))

        stage = "lectura de la corrida NetCDF"
        preparation = animation.get("data_preparation")
        precipitation = (preparation or {}).get("precipitation")
        precipitation_field = precipitation["field"] if precipitation is not None else None
        metadata = read_run(netcdf_file, animation["actors"], precipitation_field=precipitation_field)
        streamline_actors = [actor for actor in animation["actors"] if actor["type"] == "precomputed_streamlines"]
        if len(streamline_actors) > 1:
            raise ValueError(f"{metadata['description']}: la receta admite un solo actor de corrientes precalculadas.")
        identifiers = (animation["name"], scene["name"], metadata["center"], metadata["model"])
        if any(not re.fullmatch(r"[a-zA-Z0-9_-]+", name) for name in identifiers):
            raise ValueError("La animación, escena, centro y modelo requieren identificadores de letras, números, guion o guion bajo.")
        video_identity = {
            "reference": metadata["reference"], "animation": animation["name"], "scene": scene["name"],
            "center": metadata["center"], "model": metadata["model"], "software": SOFTWARE,
        }
        runtime_name = RUNTIME_NAME.format(**video_identity)
        stage = "selección del nombre de salida"
        filename = output["filename"].format(**video_identity)
        if Path(filename).name != filename or Path(filename).suffix != ".mp4":
            raise ValueError(f"output.filename debe generar un nombre MP4 sin carpetas: {filename}.")
        video_name = filename
        print(f"Met.3D: {runtime_name}", flush=True)

        stage = "preparación de datos de visualización"
        if preparation is None:
            if any(field["mask_below_surface"] for field in metadata["visualization_fields"].values()):
                raise ValueError(f"{metadata['description']}: las partículas requieren data_preparation para aplicar la máscara.")
            if metadata["offset_fields"] or metadata["surface_contours"]:
                preparation = {"surface_pressure": None, "variables": {}}
        if preparation is not None:
            preparation = {
                **preparation,
                "variables": {**metadata["shading_fields"], **preparation["variables"], **metadata["visualization_fields"]},
                "offset_fields": metadata["offset_fields"],
            }
            if precipitation is not None:
                model_file = project_root / "config" / "models" / f"{metadata['model']}.yaml"
                if not model_file.is_file():
                    raise ValueError(f"{metadata['description']}: falta {model_file} para determinar el modo de precipitación.")
                model_configuration = yaml.safe_load(model_file.read_text(encoding="utf-8"))
                model = model_configuration["model"]
                if (model["center"], model["id"]) != (metadata["center"], metadata["model"]):
                    raise ValueError(f"{metadata['description']}: el centro y el modelo no coinciden con {model_file}.")
                preparation["precipitation"] = {
                    "field": precipitation_field,
                    "mode": precipitation["mode"],
                    "source_mode": model_configuration["standardization"].get("precipitation_mode"),
                }
        if reuse_temporal and preparation is None:
            raise ValueError("No hay un NetCDF de visualización reutilizable: esta animación lee directamente el NetCDF estandarizado.")

        stage = "selección de plazos nativos"
        source_times = metadata["valid_times"]
        valid_times = source_times
        if timeline := animation.get("timeline"):
            first_hour, last_hour = timeline["min_forecast_hours"], timeline["max_forecast_hours"]
            valid_times = [time for time in valid_times if first_hour * 3600
                           <= (time - metadata["reference"]).total_seconds() <= last_hour * 3600]
            if not valid_times:
                raise ValueError(f"{metadata['description']}: no hay plazos nativos entre "
                                 f"+{first_hour:g} y +{last_hour:g} h.")
            steps = {later - earlier for earlier, later in zip(valid_times, valid_times[1:])}
            if len(steps) > 1 or any(step.total_seconds() <= 0 for step in steps):
                raise ValueError(f"{metadata['description']}: los plazos seleccionados deben tener paso uniforme y positivo.")
            metadata["valid_times"] = valid_times
            print(f"Met.3D: {len(valid_times)} plazos nativos, de {valid_times[0]} a {valid_times[-1]}.", flush=True)
        step_seconds = int((valid_times[1] - valid_times[0]).total_seconds()) if len(valid_times) > 1 else 1
        if mode == "frame":
            matching_times = [time for time in valid_times
                              if (time - metadata["reference"]).total_seconds() == frame_hour * 3600]
            if not matching_times:
                raise ValueError(f"{metadata['description']}: el plazo +{frame_hour:g} h no está en la selección nativa.")
            requested_time = matching_times[0]
            # El batch captura desde el inicio de la ventana hasta el plazo solicitado.
            valid_times = valid_times[:valid_times.index(requested_time) + 1]
            if streamline_actors or metadata["surface_contours"]:
                # El cálculo del caso comparte el banco, pero sólo exporta el plazo solicitado.
                valid_times = metadata["valid_times"] = [requested_time]

        stage = "preparación de la carpeta de trabajo"
        runtime = project_root / ".runtime" / runtime_name
        if streamline_actors or metadata["surface_contours"]:
            # Un mismo caso comparte el NetCDF temporal y el directorio de capturas.
            runtime.parent.mkdir(parents=True, exist_ok=True)
            runtime_lock = runtime.with_suffix(".lock").open("a")
            try:
                fcntl.flock(runtime_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise RuntimeError(f"{runtime_name}: ya hay una ejecución trabajando en el mismo caso.") from error
        if runtime.is_symlink():
            raise ValueError(f"La carpeta de trabajo {runtime} es un enlace simbólico.")
        if not reuse_temporal:
            if runtime.exists():
                shutil.rmtree(runtime)
            runtime.mkdir(parents=True)

        stage = "preparación de datos de visualización"
        terrain = terrain_file = terrain_area = None
        if streamline_actors or any(layer["ocean_only"] for layer in metadata["surface_contours"].values()):
            if not (preparation or {}).get("terrain_file"):
                raise ValueError(f"{metadata['description']}: declare data_preparation.terrain_file para la máscara de terreno.")
            terrain_file = project_root / preparation["terrain_file"]
            terrain_area = resolve_area(animation.get("domain"), scene, metadata)
            with Dataset(netcdf_file) as source:
                terrain = terrain_on_grid(terrain_file, source["longitude"][:], source["latitude"][:], terrain_area)
        visualization_file = netcdf_file
        if preparation is not None:
            visualization_file = prepare_run_data(netcdf_file, runtime, metadata, preparation, reuse_temporal,
                                                  terrain, terrain_file, terrain_area)

        if reuse_temporal:
            # Validar el NetCDF antes de reemplazar los fotogramas y la sesión anteriores.
            stage = "limpieza de los temporales anteriores"
            for temporary in runtime.iterdir():
                if temporary == visualization_file:
                    continue
                if temporary.is_dir() and not temporary.is_symlink():
                    shutil.rmtree(temporary)
                else:
                    temporary.unlink()

        stage = "selección de niveles y comprobación de secciones horizontales"
        metadata["section_levels"] = select_section_levels(visualization_file, metadata, scene, animation["actors"])

        if mode != "open" and preparation is None and valid_times[0] != source_times[0]:
            # Met.3D empieza el batch en el primer tiempo que encuentra en el NetCDF.
            stage = "recorte de la ventana nativa para Met.3D"
            visualization_file = runtime / "forecast_window.nc"
            write_forecast_window(netcdf_file, visualization_file, source_times.index(valid_times[0]),
                                  source_times.index(metadata["valid_times"][-1]))

        if streamline_actors:
            stage = "cálculo de líneas de corriente instantáneas"
            directory = runtime / "streamlines"
            prepare_streamlines(netcdf_file, directory, streamline_actors[0], terrain_area, terrain,
                                source_times, valid_times, metadata["reference"])
            metadata["streamlines_directory"] = directory
        stage = "captura de Met.3D"
        labelled_contours = any(actor["type"] == "surface_contours" and actor.get("labels")
                                for actor in animation["actors"])
        # El actor de texto geográfico recibe los rótulos de un plazo. Las dos
        # fuentes y el resto de la escena se cargan juntos para cada captura.
        capture_individually = mode != "open" and labelled_contours and len(valid_times) > 1
        if capture_individually:
            frames_directory = runtime / "frames"
            frames_directory.mkdir()
            for index, valid_time in enumerate(valid_times):
                capture = runtime / f"frame-{valid_time:%Y%m%dT%H%M%SZ}"
                capture.mkdir()
                frame_data = capture / "visualization.nc"
                write_forecast_window(visualization_file, frame_data, index, index)
                capture_scene(capture, frame_data, scene, animation, metadata, [valid_time],
                              step_seconds, mode, diagnostics)
                frame, = verify_frames(capture / "frames", [valid_time], output)
                frame.replace(frames_directory / f"frame-FN{index:05d}-{valid_time:%Y-%m-%dT%H%M%SZ}.png")
                if not keep_temporal:
                    shutil.rmtree(capture)
        else:
            capture_scene(runtime, visualization_file, scene, animation, metadata, valid_times,
                          step_seconds, mode, diagnostics)

        if mode != "open":
            stage = "comprobación de fotogramas"
            frames = verify_frames(runtime / "frames", valid_times, output)
            print(f"Met.3D: {len(frames)} fotogramas comprobados.", flush=True)
            video_file = output_directory / video_name
            if mode == "frame":
                stage = "entrega del fotograma"
                frame_file = video_file.with_name(f"{video_file.stem}_frame_{requested_time:%Y%m%d_%H%MZ}.png")
                deliver_products([(frames[-1], frame_file)])
                print(f"Fotograma: {frame_file}", flush=True)
            else:
                stage = "codificación del MP4 con FFmpeg"
                prepared_video = runtime / video_name
                run_command([
                    "ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error",
                    "-framerate", str(output["frames_per_second"]), "-pattern_type", "glob",
                    "-i", str(runtime / "frames" / "frame-FN*.png"), "-c:v", output["video_codec"],
                    "-pix_fmt", output["pixel_format"], "-movflags", "+faststart", str(prepared_video),
                ], diagnostics)

                products = []
                if output.get("thumbnail", False):
                    stage = "generación de la miniatura con FFmpeg"
                    thumbnail = prepared_video.with_suffix(".jpg")
                    run_command([
                        "ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-i", str(prepared_video),
                        "-frames:v", "1", "-q:v", "2", "-update", "1", str(thumbnail),
                    ], diagnostics)
                    products.append((thumbnail, video_file.with_suffix(".jpg")))
                stage = "entrega del video"
                products.append((prepared_video, video_file))
                deliver_products(products)
                for _, destination in products:
                    print(f"Entregado: {destination}", flush=True)

        stage = "limpieza de la ejecución"
        if keep_temporal:
            print(f"Temporales conservados en {runtime}", flush=True)
        else:
            shutil.rmtree(runtime)
    except (Exception, KeyboardInterrupt) as error:
        expected = isinstance(error, (OSError, RuntimeError, ValueError, KeyError, TemplateError,
                                      yaml.YAMLError, subprocess.CalledProcessError, KeyboardInterrupt))
        title = "Falló la animación" if expected else "Ocurrió un error general en la animación"
        summary = f"{title}. Etapa: {stage}. Error: {error or type(error).__name__}"
        details = [summary, f"Configuración: {config_file}", f"NetCDF: {netcdf_file}"]
        if runtime is not None and runtime.is_dir():
            details.append(f"Temporales: {runtime}")
        details.extend(("", traceback.format_exc(), *diagnostics))
        if output_directory is not None:
            try:
                output_directory.mkdir(parents=True, exist_ok=True)
                log_name = f"{Path(video_name).stem}.{uuid4().hex[:8]}.error.log"
                error_file = output_directory / log_name
                error_file.write_text("\n".join(details), encoding="utf-8")
            except OSError as log_error:
                print(f"No se pudo escribir el diagnóstico en {output_directory}: {log_error}", file=sys.stderr)
            else:
                print(f"{summary}\nDiagnóstico: {error_file}", file=sys.stderr)
                return 130 if isinstance(error, KeyboardInterrupt) else 1
        print("\n".join(details), file=sys.stderr)
        return 130 if isinstance(error, KeyboardInterrupt) else 1
    finally:
        if runtime_lock is not None:
            runtime_lock.close()
    return 0
