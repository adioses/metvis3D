"""Genera las animaciones Met.3D pendientes de los NetCDF disponibles."""

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
import fcntl
from pathlib import Path
import subprocess
import sys

from netCDF4 import Dataset
import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ANIMATION_SCRIPT = PROJECT_ROOT / "scripts" / "run_met3d_animation.py"
BATCH_LOCK = PROJECT_ROOT / ".runtime" / "met3d-batch.lock"
RETENTION_FILENAME = "{reference:%Y%m%d_%H}Z__{animation}__{scene}__{center}-{model}__{software}.mp4"


@dataclass(frozen=True)
class ForecastRun:
    netcdf_file: Path
    reference: datetime
    center: str
    model: str

    @property
    def source(self) -> str:
        return f"{self.center}-{self.model}"


@dataclass
class VideoRetention:
    directory: Path
    keep_latest: int
    series: dict[str, dict[str, Path]] = field(default_factory=dict)


def read_yaml(config_file: Path) -> dict:
    """Lee una configuración YAML y conserva su ruta en caso de error."""
    try:
        configuration = yaml.safe_load(config_file.read_text(encoding="utf-8"))
    except (OSError, ValueError, yaml.YAMLError) as error:
        raise ValueError(f"No se pudo leer la configuración {config_file}: {error}") from error
    if not isinstance(configuration, dict):
        raise ValueError(f"La configuración {config_file} debe contener un mapa YAML.")
    return configuration


def resolve_video_output(forecast_run: ForecastRun, animation: dict, scene_name: str) -> Path:
    """Resuelve el mismo destino que utiliza el lanzador para entregar el MP4."""
    output = animation["output"]
    filename = output["filename"].format(
        reference=forecast_run.reference, animation=animation["name"], scene=scene_name,
        center=forecast_run.center, model=forecast_run.model, software="met3d",
    )
    if Path(filename).name != filename or Path(filename).suffix != ".mp4":
        raise ValueError(f"output.filename debe generar un nombre MP4 sin carpetas: {filename}.")
    return (PROJECT_ROOT / output["directory"]).resolve() / filename


def write_error(error_log: Path, message: str) -> None:
    """Registra un fallo del lote con su hora UTC."""
    try:
        error_log.parent.mkdir(parents=True, exist_ok=True)
        with error_log.open("a", encoding="utf-8") as log_file:
            print(f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S UTC} | {message}", file=log_file)
    except OSError as error:
        raise OSError(f"{message}\nNo se pudo escribir el registro {error_log}: {error}") from error


def validate_video(video_file: Path, needs_thumbnail: bool) -> None:
    """Comprueba que el MP4 se puede leer y que existe la miniatura requerida."""
    if not video_file.is_file() or video_file.is_symlink():
        raise ValueError(f"No se encontró un MP4 regular en {video_file}.")
    thumbnail = video_file.with_suffix(".jpg")
    if needs_thumbnail and not thumbnail.is_file():
        raise ValueError(f"Falta la miniatura {thumbnail} para {video_file.name}.")
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets",
         "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(video_file)],
        capture_output=True, text=True, errors="replace",
    )
    packets = result.stdout.strip()
    if result.returncode or result.stderr.strip() or not packets.isdecimal() or int(packets) == 0:
        detail = result.stderr.strip() or "no contiene muestras de video legibles"
        raise ValueError(f"MP4 ilegible {video_file}: {detail}.")


def read_video_series(video_file: Path, needs_thumbnail: bool) -> tuple[dict[str, Path], list[str]]:
    """Inventaría los reemplazos completos de la misma animación, escena y modelo."""
    _, _, series_name = video_file.name.partition("__")
    videos = {}
    errors = []
    if not video_file.parent.exists():
        return videos, errors
    for candidate in sorted(video_file.parent.iterdir()):
        reference, _, candidate_series = candidate.name.partition("__")
        if candidate_series != series_name or not candidate.is_file() or candidate.is_symlink():
            continue
        try:
            date = datetime.strptime(reference, "%Y%m%d_%HZ")
            if date.strftime("%Y%m%d_%HZ") != reference:
                raise ValueError("la referencia debe tener el formato YYYYMMDD_HHZ")
            validate_video(candidate, needs_thumbnail)
        except (OSError, ValueError) as error:
            errors.append(f"Error al revisar {candidate}: {error}")
            continue
        videos[reference] = candidate
    return videos, errors


def retire_older_videos(videos: dict[str, Path], keep_latest: int) -> list[str]:
    """Retira los MP4 excedentes y las miniaturas de su mismo nombre base."""
    errors = []
    for reference in sorted(videos, reverse=True)[keep_latest:]:
        video_file = videos[reference]
        try:
            # El catálogo descubre el MP4; se retira primero para quitar el producto de la vista.
            video_file.unlink(missing_ok=True)
            del videos[reference]
            video_file.with_suffix(".jpg").unlink(missing_ok=True)
        except OSError as error:
            errors.append(f"No se pudo retirar el par de {video_file}: {error}")
    return errors


def render_recipe(config_file: Path, animation: dict, scene_name: str,
                  forecast_runs: list[ForecastRun], workers: int, error_log: Path,
                  retention: VideoRetention | None = None) -> bool:
    """Renderiza los modelos pendientes de una receta para una referencia UTC."""
    runs_by_destination = defaultdict(list)
    needs_thumbnail = animation["output"].get("thumbnail", False) if retention is not None else False
    success = True
    for forecast_run in forecast_runs:
        try:
            video_file = resolve_video_output(forecast_run, animation, scene_name)
        except (KeyError, ValueError, TypeError, IndexError) as error:
            write_error(error_log, f"No se pudo calcular el destino de {config_file} para "
                        f"{forecast_run.source}, corrida {forecast_run.reference:%Y-%m-%d %H:%M UTC}, "
                        f"{forecast_run.netcdf_file}: {error}")
            success = False
            continue
        if retention is not None and video_file.parent == retention.directory:
            reference, _, series_name = video_file.name.partition("__")
            if series_name not in retention.series:
                videos, errors = read_video_series(video_file, needs_thumbnail)
                retention.series[series_name] = videos
                for error in errors:
                    write_error(error_log, error)
                    success = False
            latest = sorted(retention.series[series_name], reverse=True)[:retention.keep_latest]
            # Los NetCDF de videos ya retirados pueden seguir presentes en la carpeta de entrada.
            if len(latest) == retention.keep_latest and reference < latest[-1]:
                continue
        if not video_file.is_file():
            runs_by_destination[video_file].append(forecast_run)

    pending_videos = []
    for video_file, destination_runs in runs_by_destination.items():
        if len(destination_runs) > 1:
            inputs = ", ".join(str(run.netcdf_file) for run in destination_runs)
            write_error(error_log, f"{config_file}: los NetCDF {inputs} comparten el destino {video_file}.")
            success = False
            continue
        pending_videos.append((destination_runs[0], video_file))

    if not pending_videos:
        return success

    def render_video(pending_video: tuple[ForecastRun, Path]) -> str | None:
        forecast_run, video_file = pending_video
        description = (f"{forecast_run.source}, corrida {forecast_run.reference:%Y-%m-%d %H:%M UTC}, "
                       f"{forecast_run.netcdf_file}, receta {config_file}")
        command = [sys.executable, str(ANIMATION_SCRIPT), "--config", str(config_file),
                   "--netcdf", str(forecast_run.netcdf_file), "--render"]
        try:
            result = subprocess.run(command, cwd=PROJECT_ROOT, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, errors="replace")
        except OSError as error:
            return f"{description}: no se pudo iniciar el lanzador Met.3D. {error}"

        if result.returncode != 0:
            return (f"{description}: el lanzador Met.3D terminó con código {result.returncode}.\n"
                    f"{result.stdout.strip()}")
        if not video_file.is_file():
            return f"{description}: el lanzador terminó sin entregar {video_file}.\n{result.stdout.strip()}"
        if retention is not None and video_file.parent == retention.directory:
            try:
                validate_video(video_file, needs_thumbnail)
            except (OSError, ValueError) as error:
                return f"{description}: el video entregado no cumple la retención. {error}"
        return None

    # El paralelismo se limita a modelos de una sola receta y referencia UTC.
    with ThreadPoolExecutor(max_workers=min(workers, len(pending_videos))) as executor:
        renders = {executor.submit(render_video, pending): pending[1] for pending in pending_videos}
        for completed in as_completed(renders):
            error = completed.result()
            if error is not None:
                write_error(error_log, error)
                success = False
                continue
            video_file = renders[completed]
            if retention is not None and video_file.parent == retention.directory:
                reference, _, series_name = video_file.name.partition("__")
                videos = retention.series[series_name]
                videos[reference] = video_file
                for error in retire_older_videos(videos, retention.keep_latest):
                    write_error(error_log, error)
                    success = False
    return success


def run_batch(configuration: dict, error_log: Path) -> int:
    """Lee los NetCDF disponibles y ejecuta las recetas en orden de corrida."""
    netcdf_directory = PROJECT_ROOT / configuration["netcdf_directory"]
    execution = configuration["execution"]
    max_parallel_models = configuration["max_parallel_models"]
    if execution not in ("serial", "parallel"):
        raise ValueError("execution debe ser serial o parallel.")
    if type(max_parallel_models) is not int or max_parallel_models < 1:
        raise ValueError("max_parallel_models debe ser un entero positivo.")

    retention = None
    retention_config = configuration.get("retention")
    if retention_config is not None:
        if not isinstance(retention_config, dict):
            raise ValueError("retention debe contener un mapa YAML.")
        keep_latest = retention_config["keep_latest"]
        if type(keep_latest) is not int or keep_latest < 1:
            raise ValueError("retention.keep_latest debe ser un entero positivo.")
        retention = VideoRetention((PROJECT_ROOT / retention_config["directory"]).resolve(), keep_latest)

    animation_configs = configuration["animations"]
    if isinstance(animation_configs, dict):
        named_recipes = animation_configs.items()
    elif isinstance(animation_configs, list):
        named_recipes = enumerate(animation_configs, 1)
    else:
        raise ValueError("animations debe ser un mapa de recetas por nombre o una lista de recetas.")

    recipes = []
    for name, recipe in named_recipes:
        if not isinstance(recipe, dict):
            raise ValueError(f"animations[{name}]: la receta debe contener un mapa YAML.")
        enabled = recipe.get("enable", True)
        if type(enabled) is not bool:
            raise ValueError(f"animations[{name}].enable debe ser true o false.")
        if not enabled:
            continue
        config_file = PROJECT_ROOT / recipe["config"]
        models = recipe["models"]
        if not isinstance(models, list) or any(not isinstance(model, str) for model in models):
            raise ValueError(f"{config_file}: models debe ser una lista de identificadores centro-modelo.")
        recipe_execution = recipe.get("execution", execution)
        if recipe_execution not in ("serial", "parallel"):
            raise ValueError(f"{config_file}: execution debe ser serial o parallel.")
        recipe_limit = recipe.get("max_parallel_models", max_parallel_models)
        if recipe_limit == "all":
            recipe_limit = len(models)
        elif type(recipe_limit) is not int or recipe_limit < 1:
            raise ValueError(f"{config_file}: max_parallel_models debe ser un entero positivo o all.")
        workers = recipe_limit if execution == recipe_execution == "parallel" else 1
        animation = read_yaml(config_file)
        scene = read_yaml(PROJECT_ROOT / animation["scene"])
        if retention is not None:
            output_directory = (PROJECT_ROOT / animation["output"]["directory"]).resolve()
            if output_directory == retention.directory and animation["output"]["filename"] != RETENTION_FILENAME:
                raise ValueError(f"{config_file}: la retención requiere el patrón {RETENTION_FILENAME}.")
        recipes.append((config_file, animation, scene["name"], models, workers))

    BATCH_LOCK.parent.mkdir(parents=True, exist_ok=True)
    with BATCH_LOCK.open("a") as lock_file:
        try:
            fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            # Otro lote está atendiendo las corridas disponibles.
            return 0

        # La carpeta la administra el flujo de entrega de NetCDF; se enumera una vez por lote.
        netcdf_files = sorted(path for path in netcdf_directory.iterdir()
                              if path.suffix == ".nc" and path.is_file())
        runs_by_reference = defaultdict(list)
        failed = False
        for netcdf_file in netcdf_files:
            try:
                with Dataset(netcdf_file, "r") as dataset:
                    if missing := {"forecast_date", "center", "model"} - set(dataset.ncattrs()):
                        raise ValueError(f"Faltan atributos de corrida: {', '.join(sorted(missing))}.")
                    reference = datetime.fromisoformat(dataset.forecast_date)
                    reference = (reference.replace(tzinfo=timezone.utc) if reference.tzinfo is None
                                 else reference.astimezone(timezone.utc))
                    forecast_run = ForecastRun(netcdf_file, reference, dataset.center.strip().lower(),
                                               dataset.model.strip().lower())
            except (OSError, RuntimeError, ValueError, TypeError, AttributeError) as error:
                write_error(error_log, f"No se pudo leer la identidad de la corrida en {netcdf_file}: {error}")
                failed = True
                continue
            runs_by_reference[reference].append(forecast_run)

        # La referencia del NetCDF determina el orden, independientemente del nombre del archivo.
        for reference in sorted(runs_by_reference):
            for config_file, animation, scene_name, models, workers in recipes:
                forecast_runs = [run for run in runs_by_reference[reference] if run.source in models]
                if not render_recipe(config_file, animation, scene_name, forecast_runs, workers, error_log, retention):
                    failed = True
        return int(failed)


def main() -> int:
    """Lee la YAML y comunica el resultado del lote a cron."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=PROJECT_ROOT / "config/met3d/automation.yaml",
                        help="YAML de automatización de Met.3D")
    config_file = parser.parse_args().config.resolve()
    error_log = None
    try:
        configuration = read_yaml(config_file)
        error_log = PROJECT_ROOT / configuration["error_log"]
        return run_batch(configuration, error_log)
    except (OSError, KeyError, TypeError, ValueError, RuntimeError) as error:
        message = f"Falló el lote de Met.3D ({config_file}): {error}"
        if error_log is not None:
            try:
                write_error(error_log, message)
            except OSError as log_error:
                print(log_error, file=sys.stderr)
        else:
            print(message, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
