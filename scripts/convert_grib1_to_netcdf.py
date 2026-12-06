"""Convierte una ventana de ERA5 desde los pares diarios GRIB1 a un NetCDF."""

from __future__ import annotations

import argparse
import logging
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from standardize.era5_grib1_to_grib2 import MODEL_CONFIGURATION, prepare_grib2_files
from standardize.era5_to_netcdf import ERA5toNetCDF


logger = logging.getLogger(__name__)


def parse_arguments() -> argparse.Namespace:
    """Lee el inicio UTC, el horizonte y la salida solicitados para ERA5."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", required=True, help="Fecha de inicio UTC en formato YYYYMMDD.")
    parser.add_argument("--init-hour", type=int, required=True, help="Hora de inicio UTC de ERA5.")
    parser.add_argument("--forecast-hours", type=int, required=True, help="Horizonte inclusivo en horas desde el inicio.")
    parser.add_argument(
        "--model-configuration",
        type=Path,
        default=MODEL_CONFIGURATION,
        help="YAML de los pares diarios y parámetros ERA5.",
    )
    parser.add_argument(
        "--definitions-configuration",
        type=Path,
        default=PROJECT_ROOT / "config" / "grib2-definitions.yaml",
        help="YAML con definiciones y remapeos GRIB2.",
    )
    parser.add_argument(
        "--area",
        type=float,
        nargs=4,
        metavar=("WEST", "SOUTH", "EAST", "NORTH"),
        help="Recorte geográfico en -180..180. Al omitirlo se conserva el dominio completo.",
    )
    parser.add_argument(
        "--output-directory",
        type=Path,
        default=PROJECT_ROOT / "data" / "standardized",
        help="Directorio para el NetCDF final.",
    )
    return parser.parse_args()


def expected_valid_times(date: str, init_hour: int, forecast_hours: int, time_step: int) -> list[datetime]:
    """Construye los tiempos esperados en la cadencia nativa de ERA5."""
    if type(time_step) is not int or time_step <= 0 or 24 % time_step:
        raise ValueError(f"Cadencia diaria de ERA5 inválida: {time_step}.")
    if not re.fullmatch(r"[0-9]{8}", date):
        raise ValueError(f"--date debe usar el formato YYYYMMDD para ERA5: {date}.")
    try:
        start_time = datetime.strptime(date, "%Y%m%d").replace(hour=init_hour)
    except ValueError as error:
        raise ValueError(f"Inicio UTC de ERA5 inválido: {date} a las {init_hour}Z. {error}") from error
    if init_hour % time_step or forecast_hours <= 0 or forecast_hours % time_step:
        raise ValueError(
            f"ERA5 {start_time:%Y-%m-%d %HZ}: el inicio y el horizonte deben ajustarse a la cadencia "
            f"de {time_step} h y el horizonte debe ser positivo ({forecast_hours} h)."
        )
    return [start_time + timedelta(hours=hour) for hour in range(0, forecast_hours + 1, time_step)]


def resolve_daily_pairs(
    source_directory: Path, file_templates: dict[str, str], valid_times: list[datetime]
) -> dict[str, dict[str, Path]]:
    """Localiza los pares de la ventana y los archivos previos que puedan aportar acumulados."""
    initial_times = {}
    for valid_time in valid_times:
        initial_times.setdefault(valid_time.date(), valid_time)

    run = f"ERA5 {valid_times[0]:%Y-%m-%d %HZ}"
    previous_day = valid_times[0].date() - timedelta(days=1)
    pairs = {}
    for day in (previous_day, *initial_times):
        date = f"{day:%Y%m%d}"
        pair = {product: source_directory / template.format(date=date) for product, template in file_templates.items()}
        missing = [path for path in pair.values() if not path.is_file()]
        first_time = initial_times.get(day)
        if missing and first_time is not None and first_time != valid_times[-1]:
            raise RuntimeError(
                f"{run}: par diario incompleto para {first_time:%Y-%m-%d %H:%M} UTC. "
                f"Falta {', '.join(map(str, missing))}."
            )
        available = {product: path for product, path in pair.items() if path not in missing}
        if available:
            pairs[date] = available
    return pairs


def run_conversion(arguments: argparse.Namespace) -> Path:
    """Localiza los GRIB1, prepara los GRIB2 y encadena el escritor NetCDF."""
    # Leer la configuración de ERA5 y construir la ventana solicitada.
    try:
        configuration = yaml.safe_load(arguments.model_configuration.read_text(encoding="utf-8"))
        source = configuration["source"]
        source_directory = PROJECT_ROOT / source["directory_template"]
        time_step = source["time_step_hours"]
        file_templates = {product: source["file_templates"][product] for product in ("pl", "sl")}
        param_ids = {"pl": set(), "sl": set()}
        variables = configuration["selected_variables"]
        for name, variable in variables.items():
            param_id = variable["param_id"]
            selected = param_ids[variable["source"]]
            if type(param_id) is not int or param_id in selected:
                raise ValueError(f"paramId inválido o repetido para {name}: {param_id}.")
            selected.add(param_id)
        if any("{date}" not in template for template in file_templates.values()):
            raise ValueError("Las plantillas pl y sl deben incluir {date}.")
        model = configuration["model"]["id"]
        center = configuration["model"]["center"]
        standardization = configuration["standardization"]
        longitude_range = standardization["longitude_range"]
    except (OSError, yaml.YAMLError, KeyError, TypeError, AttributeError, ValueError) as error:
        raise RuntimeError(f"Configuración de ERA5 inválida en {arguments.model_configuration}: {error}") from error

    valid_times = expected_valid_times(arguments.date, arguments.init_hour, arguments.forecast_hours, time_step)
    start_time = valid_times[0]
    run = f"ERA5 {start_time:%Y-%m-%d %HZ}"
    if not arguments.definitions_configuration.is_file():
        raise ValueError(f"{run}: no existe la configuración GRIB2 en {arguments.definitions_configuration}.")
    daily_pairs = resolve_daily_pairs(source_directory, file_templates, valid_times)
    output_directory = arguments.output_directory.resolve()
    raw_directory = (PROJECT_ROOT / "data" / "raw").resolve()
    if output_directory.is_relative_to(raw_directory) or output_directory.is_relative_to(source_directory.resolve()):
        raise ValueError(f"{run}: el destino está dentro de los datos originales: {output_directory}.")

    # Traducir los GRIB1 y seleccionar exclusivamente los tiempos pedidos.
    output_directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".era5-", dir=output_directory) as temporary_directory:
        temporary_path = Path(temporary_directory)
        grouped_files = prepare_grib2_files(daily_pairs, param_ids, temporary_path, valid_times)
        grouped_by_name = {path.name: path for path in grouped_files}
        grib_files = []
        for valid_time in valid_times:
            grib_file = grouped_by_name.get(f"ERA5_{valid_time:%Y%m%d_%H%M}.grib2")
            if grib_file is not None:
                grib_files.append(grib_file)
            elif valid_time == valid_times[-1]:
                logger.info("%s: extremo sin datos a %s UTC.", run, valid_time.strftime("%Y-%m-%d %H:%M"))
            else:
                raise RuntimeError(f"{run}: faltan los datos de {valid_time:%Y-%m-%d %H:%M} UTC.")

        # El conversor heredado valida el mínimo de archivos y escribe el NetCDF completo.
        converter = ERA5toNetCDF(
            grib_files,
            start_time=start_time,
            model=model,
            center=center,
            configuration_yml=arguments.definitions_configuration,
            area=tuple(arguments.area) if arguments.area is not None else None,
            longitude_convention=longitude_range,
            variables=list(variables),
            least_significant_digits=standardization.get("least_significant_digit"),
        )
        netcdf_ready = converter.run_conversion(temporary_path)
        netcdf_output = output_directory / netcdf_ready.name
        try:
            netcdf_output.hardlink_to(netcdf_ready)
        except FileExistsError as error:
            raise RuntimeError(f"{run}: ya existe el NetCDF {netcdf_output}.") from error

    logger.info("Conversión de %s completada: %s", run, netcdf_output)
    return netcdf_output


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        run_conversion(parse_arguments())
    except (OSError, RuntimeError, ValueError, yaml.YAMLError) as error:
        raise SystemExit(str(error)) from error
