"""Convierte una ventana de ERA5 desde bloques GRIB1 de presión y superficie.

Uso:
    python scripts/convert_grib1_to_netcdf.py \
        --input-directory data/raw/ERA5/yaku

    Convertir solo determinadas horas indicando fecha y hora de inicio
    python scripts/convert_grib1_to_netcdf.py \
        --input-directory data/raw/ERA5/ \
        --date 20230304 --init-hour 00 --forecast-hours 120 \
        --output-directory data/standardized/
"""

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

from standardize.era5_grib1_to_grib2 import prepare_grib2_files
from standardize.era5_to_netcdf import ERA5toNetCDF


MODEL_CONFIGURATION = PROJECT_ROOT / "config" / "models" / "era5.yaml"
BLOCK_FILENAME = re.compile(r"ERA5-(?P<start>[0-9]{8})-(?P<end>[0-9]{8})-(?P<product>pl|sl)\.grib")
logger = logging.getLogger(__name__)


def parse_arguments() -> argparse.Namespace:
    """Lee la carpeta de GRIB1 y, opcionalmente, un período dentro de ella."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-directory", type=Path, required=True, help="Carpeta con los pares GRIB1 pl y sl de ERA5.")
    window = parser.add_argument_group(
        "Ventana UTC opcional", "Use las tres opciones juntas o convierta la carpeta completa."
    )
    window.add_argument("--date", help="Fecha de inicio UTC en formato YYYYMMDD.")
    window.add_argument("--init-hour", type=int, help="Hora de inicio UTC de ERA5.")
    window.add_argument("--forecast-hours", type=int, help="Horizonte inclusivo en horas desde el inicio.")
    parser.add_argument(
        "--model-configuration",
        type=Path,
        default=MODEL_CONFIGURATION,
        help="YAML del modelo ERA5.",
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
    arguments = parser.parse_args()
    window_options = (arguments.date, arguments.init_hour, arguments.forecast_hours)
    if any(value is not None for value in window_options) and None in window_options:
        parser.error("Use --date, --init-hour y --forecast-hours juntos para seleccionar una ventana ERA5.")
    return arguments


def resolve_block_pairs(source_directory: Path) -> dict[tuple[datetime, datetime], dict[str, Path]]:
    """Identifica el rango inclusivo y el producto por el nombre de cada GRIB1."""
    if not source_directory.is_dir():
        raise RuntimeError(f"No existe la carpeta de entrada ERA5 {source_directory}.")

    pairs: dict[tuple[datetime, datetime], dict[str, Path]] = {}
    for grib_file in source_directory.iterdir():
        match = BLOCK_FILENAME.fullmatch(grib_file.name)
        if match is None or not grib_file.is_file():
            continue
        try:
            block_start = datetime.strptime(match["start"], "%Y%m%d")
            block_end = datetime.strptime(match["end"], "%Y%m%d")
        except ValueError as error:
            raise ValueError(f"ERA5: fechas inválidas en {grib_file}. {error}") from error
        if block_end < block_start:
            raise ValueError(f"ERA5: fecha final anterior al inicio en {grib_file}.")
        pairs.setdefault((block_start, block_end), {})[match["product"]] = grib_file

    if not pairs:
        raise RuntimeError(
            f"No se encontraron bloques ERA5 con formato ERA5-AAAAMMDD-AAAAMMDD-pl/sl.grib en {source_directory}."
        )
    return pairs


def select_block_times(
    block_pairs: dict[tuple[datetime, datetime], dict[str, Path]],
    start_time: datetime,
    end_time: datetime,
    time_step: timedelta,
    source_directory: Path,
) -> list[tuple[dict[str, Path], list[datetime]]]:
    """Comprueba los pares y la continuidad de los bloques en la ventana seleccionada."""
    blocks = []
    next_time = start_time
    for (block_start, last_day), pair in sorted(block_pairs.items()):
        first_time = max(block_start, start_time)
        last_time = min(last_day + timedelta(days=1) - time_step, end_time)
        if first_time > last_time:
            continue

        block = f"ERA5 {block_start:%Y-%m-%d} a {last_day:%Y-%m-%d} en {source_directory}"
        if first_time > next_time:
            raise RuntimeError(f"{block}: falta un bloque para {next_time:%Y-%m-%d %H:%M} UTC.")
        if first_time < next_time:
            raise RuntimeError(f"{block}: bloques solapados a partir de {first_time:%Y-%m-%d %H:%M} UTC.")
        for product in ("pl", "sl"):
            if product not in pair:
                filename = f"ERA5-{block_start:%Y%m%d}-{last_day:%Y%m%d}-{product}.grib"
                raise RuntimeError(f"{block}: par incompleto. Falta {filename}.")

        time_count = (last_time - first_time) // time_step + 1
        valid_times = [first_time + index * time_step for index in range(time_count)]
        blocks.append((pair, valid_times))
        next_time = last_time + time_step

    if next_time <= end_time:
        raise RuntimeError(f"ERA5: falta un bloque para {next_time:%Y-%m-%d %H:%M} UTC en {source_directory}.")
    return blocks


def run_conversion(arguments: argparse.Namespace) -> Path:
    """Localiza los GRIB1, prepara los GRIB2 y encadena el escritor NetCDF."""
    # Leer la configuración del modelo y la cadencia de los bloques ERA5 descargados.
    try:
        configuration = yaml.safe_load(arguments.model_configuration.read_text(encoding="utf-8"))
        time_step_hours = configuration["download"]["time_step_hours"]
        if type(time_step_hours) is not int or time_step_hours <= 0 or 24 % time_step_hours:
            raise ValueError(f"Cadencia de ERA5 inválida: {time_step_hours}.")
        model = configuration["model"]["id"]
        center = configuration["model"]["center"]
        standardization = configuration["standardization"]
        longitude_range = standardization["longitude_range"]
    except (OSError, yaml.YAMLError, KeyError, TypeError, ValueError) as error:
        raise RuntimeError(f"Configuración de ERA5 inválida en {arguments.model_configuration}: {error}") from error

    # Revisar los pares que cubren la ventana solicitada o la carpeta completa.
    source_directory = arguments.input_directory.resolve()
    block_pairs = resolve_block_pairs(source_directory)
    time_step = timedelta(hours=time_step_hours)
    if arguments.date is None:
        start_time = min(block_start for block_start, _ in block_pairs)
        last_day = max(block_end for _, block_end in block_pairs)
        end_time = last_day + timedelta(days=1) - time_step
    else:
        if not re.fullmatch(r"[0-9]{8}", arguments.date):
            raise ValueError(f"--date debe usar el formato YYYYMMDD para ERA5: {arguments.date}.")
        try:
            start_time = datetime.strptime(arguments.date, "%Y%m%d").replace(hour=arguments.init_hour)
        except ValueError as error:
            raise ValueError(f"Inicio UTC de ERA5 inválido: {arguments.date} a las {arguments.init_hour}Z. {error}") from error
        forecast_hours = arguments.forecast_hours
        if arguments.init_hour % time_step_hours or forecast_hours <= 0 or forecast_hours % time_step_hours:
            raise ValueError(f"ERA5: el inicio y el horizonte positivo deben ajustarse a la cadencia de {time_step_hours} h.")
        end_time = start_time + timedelta(hours=forecast_hours)

    run = f"ERA5 {start_time:%Y-%m-%d %HZ}"
    if end_time - start_time < 2 * time_step:
        raise ValueError(f"{run}: se requieren al menos tres tiempos válidos para convertir a NetCDF.")
    blocks = select_block_times(block_pairs, start_time, end_time, time_step, source_directory)
    if not arguments.definitions_configuration.is_file():
        raise ValueError(f"{run}: no existe la configuración GRIB2 en {arguments.definitions_configuration}.")
    output_directory = arguments.output_directory.resolve()
    raw_directory = (PROJECT_ROOT / "data" / "raw").resolve()
    if output_directory.is_relative_to(raw_directory) or output_directory.is_relative_to(source_directory):
        raise ValueError(f"{run}: el destino está dentro de los datos originales: {output_directory}.")

    # Traducir todos los campos de las horas seleccionadas y escribir el NetCDF.
    logger.info("%s a %sZ. Pares GRIB1 por procesar (%d).", run, end_time.strftime("%Y-%m-%d %H"), len(blocks))
    output_directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".era5-", dir=output_directory) as temporary_directory:
        temporary_path = Path(temporary_directory)
        grib_files = prepare_grib2_files(blocks, temporary_path)
        logger.info("Escribiendo el NetCDF de %s con %d tiempos válidos.", run, len(grib_files))
        converter = ERA5toNetCDF(
            grib_files,
            start_time=start_time,
            model=model,
            center=center,
            configuration_yml=arguments.definitions_configuration,
            area=tuple(arguments.area) if arguments.area is not None else None,
            longitude_convention=longitude_range,
            least_significant_digits=standardization.get("least_significant_digit"),
        )
        netcdf_ready = converter.run_conversion(temporary_path)

        # Publicar el archivo cuando el escritor haya cerrado el NetCDF.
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
