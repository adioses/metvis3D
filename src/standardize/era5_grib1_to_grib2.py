r"""Prepara un GRIB2 de ERA5 por tiempo válido a partir de los pares diarios pl y sl.

Uso:
    python src/standardize/era5_grib1_to_grib2.py data/raw/ERA5
"""

from __future__ import annotations

import argparse
import logging
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[2]
MODEL_CONFIGURATION = PROJECT_ROOT / "config" / "models" / "era5.yaml"
logger = logging.getLogger(__name__)


def run_eccodes(command: list[str], grib_context: str) -> None:
    """Ejecuta ecCodes e indica qué archivos fallaron si se detiene la traducción."""

    try:
        subprocess.run(command, check=True, capture_output=True, text=True)
    except FileNotFoundError as error:
        raise RuntimeError(f"No se encontró {command[0]} en el entorno de ERA5.") from error
    except subprocess.CalledProcessError as error:
        detail = error.stderr.strip() or str(error)
        raise RuntimeError(f"Falló {command[0]} para ERA5 ({grib_context}): {detail}") from error


def convert_grib1_messages(
    grib_file: Path, grib2_file: Path, param_ids: set[int], valid_times: str | None = None
) -> None:
    """Traduce los parámetros seleccionados y conserva la referencia de cada mensaje."""

    selection = "paramId=" + "/".join(map(str, sorted(param_ids)))
    if valid_times is not None:
        selection += f",{valid_times}"
    command = ["grib_set", "-S", "-w", selection, "-s", "edition=2", str(grib_file), str(grib2_file)]
    run_eccodes(command, str(grib_file))


def group_grib2_by_valid_time(grib_files: list[Path], directory: Path, grib_context: str) -> list[Path]:
    """Agrupa presión y superficie por el fin del período de validez."""

    output_pattern = directory / "ERA5_[validityDate]_[validityTime].grib2"
    run_eccodes(["grib_copy", *map(str, grib_files), str(output_pattern)], grib_context)
    return sorted(directory.glob("ERA5_*.grib2"))


def prepare_grib2_files(
    daily_pairs: dict[str, dict[str, Path]],
    param_ids: dict[str, set[int]],
    output_directory: Path,
    valid_times: list[datetime] | None = None,
) -> list[Path]:
    """Traduce los pares diarios y reúne presión y superficie por tiempo válido."""

    selection = None
    if valid_times is not None:
        dates = "/".join(sorted({f"{time:%Y%m%d}" for time in valid_times}))
        hours = "/".join(map(str, sorted({time.hour * 100 + time.minute for time in valid_times})))
        selection = f"validityDate={dates},validityTime={hours}"

    with TemporaryDirectory(prefix="era5-diario-") as temporary_directory:
        converted_files = []
        for date, pair in sorted(daily_pairs.items()):
            logger.info("Traduciendo los GRIB1 de ERA5 para %s.", date)
            for product, grib_file in pair.items():
                if not param_ids[product]:
                    continue
                converted_file = Path(temporary_directory) / f"{date}-{product}.grib2"
                convert_grib1_messages(grib_file, converted_file, param_ids[product], selection)
                if converted_file.is_file() and converted_file.stat().st_size:
                    converted_files.append(converted_file)

        if not converted_files:
            return []
        return group_grib2_by_valid_time(converted_files, output_directory, str(output_directory))


def run_conversion(input_directory: Path, output_directory: Path | None, configuration_file: Path) -> list[Path]:
    """Convierte los parámetros disponibles y agrupa sus mensajes por fecha y hora válidas."""

    # El origen distingue parámetros con el mismo ID, como el geopotencial en pl y sl.
    try:
        configuration = yaml.safe_load(configuration_file.read_text(encoding="utf-8"))
        param_ids = {"pl": set(), "sl": set()}
        file_templates = {product: configuration["source"]["file_templates"][product] for product in param_ids}
        if output_directory is None:
            output_template = configuration["grib2"]["output_directory_template"]
        for variable in configuration["selected_variables"].values():
            param_ids[variable["source"]].add(variable["param_id"])
    except (OSError, yaml.YAMLError, KeyError, TypeError, AttributeError) as error:
        raise RuntimeError(f"Configuración de ERA5 inválida o inaccesible en {configuration_file}: {error}") from error

    # Los dos extremos de la fecha en los nombres diarios identifican el mismo día.
    daily_pairs: dict[str, dict[str, Path]] = {}
    for product, template in file_templates.items():
        if "{date}" not in template:
            raise ValueError(f"El patrón de ERA5 {product} debe incluir {{date}} en {configuration_file}.")
        date_token = re.escape("{date}")
        pattern = re.escape(template).replace(date_token, r"(?P<date>[0-9]{8})", 1)
        pattern = re.compile(pattern.replace(date_token, r"(?P=date)"))
        for grib_file in input_directory.iterdir():
            match = pattern.fullmatch(grib_file.name)
            if match and grib_file.is_file():
                daily_pairs.setdefault(match["date"], {})[product] = grib_file

    if not daily_pairs:
        raise RuntimeError(f"No se encontraron archivos diarios pl o sl de ERA5 en {input_directory}.")
    for date, pair in sorted(daily_pairs.items()):
        missing = param_ids.keys() - pair.keys()
        if missing:
            raise RuntimeError(f"Par ERA5 incompleto para {date} en {input_directory}: falta {', '.join(sorted(missing))}.")

    with TemporaryDirectory(prefix="era5-") as temporary_directory:
        grouped_files = prepare_grib2_files(daily_pairs, param_ids, Path(temporary_directory))
        if not grouped_files:
            raise RuntimeError(f"Ningún parámetro configurado está presente en los GRIB1 de ERA5 en {input_directory}.")

        # La fecha es la de validez del mensaje, incluso si su acumulación empezó el día anterior.
        raw_directory = (PROJECT_ROOT / "data" / "raw").resolve()
        destinations = {}
        for grib2_file in grouped_files:
            match = re.fullmatch(r"ERA5_([0-9]{8})_[0-9]{4}\.grib2", grib2_file.name)
            if match is None:
                raise RuntimeError(f"No se pudo identificar el tiempo válido del GRIB2 de ERA5 {grib2_file.name}.")
            valid_date = match[1]
            directory = output_directory
            if directory is None:
                directory = PROJECT_ROOT / output_template.format(date=valid_date)
            directory = directory.resolve()
            era5_daily_directory = raw_directory / "ERA5" / valid_date
            if directory.is_relative_to(raw_directory) and directory != era5_daily_directory:
                raise ValueError(f"En data/raw, los GRIB2 de ERA5 para {valid_date} se guardan en {era5_daily_directory}.")
            destinations[grib2_file] = directory / grib2_file.name

        grib2_files = []
        try:
            for grib2_file, destination in destinations.items():
                destination.parent.mkdir(parents=True, exist_ok=True)
                with TemporaryDirectory(prefix=".era5-", dir=destination.parent) as destination_temporary:
                    grib2_ready = Path(destination_temporary) / grib2_file.name
                    shutil.copyfile(grib2_file, grib2_ready)
                    destination.hardlink_to(grib2_ready)
                grib2_files.append(destination)
        except OSError as error:
            for grib2_file in grib2_files:
                grib2_file.unlink()
            raise RuntimeError(f"No se pudo guardar el GRIB2 de ERA5 {destination}: {error}") from error

    print(f"GRIB2 de ERA5 generados en {output_directory or output_template}: {len(grib2_files)}")
    return grib2_files


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input_directory", type=Path, help="Carpeta con los pares diarios pl y sl de ERA5.")
    parser.add_argument(
        "output_directory", type=Path, nargs="?",
        help="Carpeta de salida opcional. Por defecto se usa la plantilla diaria del YAML.",
    )
    parser.add_argument("--config", type=Path, default=MODEL_CONFIGURATION, help="YAML de ERA5 con los parámetros GRIB1.")
    arguments = parser.parse_args()
    try:
        run_conversion(arguments.input_directory, arguments.output_directory, arguments.config)
    except (OSError, RuntimeError, ValueError) as error:
        raise SystemExit(str(error)) from error
