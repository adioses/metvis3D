"""Prepara un GRIB2 temporal de ERA5 por hora válida."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

import eccodes


logger = logging.getLogger(__name__)


def prepare_grib2_files(
    blocks: list[tuple[dict[str, Path], list[datetime]]], output_directory: Path
) -> list[Path]:
    """Traduce presión y superficie y comprueba la cobertura de cada producto."""

    grib2_files = []
    for pair, valid_times in blocks:
        # El tiempo válido coincide con el extremo final del acumulado de precipitación.
        hourly_files = {
            (int(f"{valid_time:%Y%m%d}"), valid_time.hour * 100):
            output_directory / f"ERA5_{valid_time:%Y%m%d_%H%M}.grib2"
            for valid_time in valid_times
        }
        for product in ("pl", "sl"):
            grib_file = pair[product]
            context = f"ERA5 {product}, archivo {grib_file}"
            logger.info(
                "%s. Traduciendo de %s a %s UTC.", context,
                valid_times[0].strftime("%Y-%m-%d %H:%M"), valid_times[-1].strftime("%Y-%m-%d %H:%M"),
            )
            available_times = set()
            try:
                with grib_file.open("rb") as source:
                    while (message := eccodes.codes_grib_new_from_file(source)) is not None:
                        try:
                            valid_time = (
                                eccodes.codes_get_long(message, "validityDate"),
                                eccodes.codes_get_long(message, "validityTime"),
                            )
                            grib2_file = hourly_files.get(valid_time)
                            if grib2_file is not None:
                                eccodes.codes_set(message, "edition", 2)
                                with grib2_file.open("ab") as destination:
                                    eccodes.codes_write(message, destination)
                                available_times.add(valid_time)
                        finally:
                            eccodes.codes_release(message)
            except (OSError, eccodes.CodesInternalError) as error:
                raise RuntimeError(f"{context}: error al preparar los GRIB2. {error}") from error

            missing_times = hourly_files.keys() - available_times
            if missing_times:
                missing_date, missing_hour = min(missing_times)
                raise RuntimeError(f"{context}: faltan datos para {missing_date:08d} {missing_hour:04d} UTC.")

        grib2_files.extend(hourly_files.values())

    return grib2_files
