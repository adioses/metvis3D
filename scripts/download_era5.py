"""Descarga pares diarios ERA5 en GRIB1 desde el Climate Data Store."""

from __future__ import annotations

import argparse
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory


PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODEL_CONFIGURATION = PROJECT_ROOT / "config" / "models" / "era5.yaml"
DEFAULT_AREA = (-130, -60, -10, 30)
DEFAULT_PRESSURE_LEVELS = (
    1000, 950, 925, 900, 850, 800, 750, 700, 600, 500, 400, 300, 250, 200, 100
)
CDS_DATASETS = {
    "pl": "reanalysis-era5-pressure-levels",
    "sl": "reanalysis-era5-single-levels",
}
CDS_VARIABLES = {
    129: "geopotential",
    130: "temperature",
    131: "u_component_of_wind",
    132: "v_component_of_wind",
    133: "specific_humidity",
    134: "surface_pressure",
    135: "vertical_velocity",
    151: "mean_sea_level_pressure",
    157: "relative_humidity",
    164: "total_cloud_cover",
    165: "10m_u_component_of_wind",
    166: "10m_v_component_of_wind",
    167: "2m_temperature",
    228: "total_precipitation",
}


def parse_arguments() -> argparse.Namespace:
    """Lee dos fechas UTC inclusivas, la selección meteorológica y el destino."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-date", required=True, type=date.fromisoformat, help="Primera fecha UTC (AAAA-MM-DD).")
    parser.add_argument("--end-date", required=True, type=date.fromisoformat, help="Última fecha UTC (AAAA-MM-DD).")
    parser.add_argument("--output-directory", required=True, type=Path, help="Carpeta para los pares GRIB1 diarios.")
    parser.add_argument(
        "--frequency-hours", type=int, choices=(1, 3, 6, 12), default=3,
        help="Intervalo UTC en horas (3 por defecto).",
    )
    parser.add_argument(
        "--area", type=float, nargs=4, metavar=("OESTE", "SUR", "ESTE", "NORTE"), default=DEFAULT_AREA,
        help="Dominio en grados (-130 -60 -10 30 por defecto).",
    )
    parser.add_argument(
        "--pressure-levels", type=int, nargs="+", default=DEFAULT_PRESSURE_LEVELS, metavar="HPA",
        help=f"Lista de niveles isobáricos en hPa (por defecto: {', '.join(map(str, DEFAULT_PRESSURE_LEVELS))}).",
    )
    arguments = parser.parse_args()
    if arguments.end_date < arguments.start_date:
        parser.error("La fecha final de ERA5 debe ser igual o posterior a la inicial.")
    return arguments


def run_download(arguments: argparse.Namespace) -> None:
    """Prepara las solicitudes al CDS y descarga los pares diarios de presión y superficie."""
    try:
        import cdsapi
        import yaml
    except ImportError as error:
        raise RuntimeError(f"Instale las dependencias con python -m pip install 'cdsapi>=0.7.7' PyYAML. {error}") from error

    # El YAML identifica los campos canónicos y el CDS utiliza sus nombres de catálogo.
    try:
        configuration = yaml.safe_load(MODEL_CONFIGURATION.read_text(encoding="utf-8"))
        templates = {product: configuration["source"]["file_templates"][product] for product in CDS_DATASETS}
        variables = {product: [] for product in CDS_DATASETS}
        for field in configuration["selected_variables"].values():
            variables[field["source"]].append(CDS_VARIABLES[field["param_id"]])
    except (OSError, yaml.YAMLError, KeyError, TypeError, AttributeError) as error:
        raise RuntimeError(f"No se pudo leer la selección de ERA5 en {MODEL_CONFIGURATION}: {error}") from error

    # El CDS pide norte, oeste, sur y este. Se conserva su malla atmosférica de 0,25°.
    west, south, east, north = arguments.area
    hours = [f"{hour:02d}:00" for hour in range(0, 24, arguments.frequency_hours)]
    pressure_levels = [str(level) for level in arguments.pressure_levels]
    common_request = {
        "product_type": ["reanalysis"],
        "time": hours,
        "area": [north, west, south, east],
        "data_format": "grib",
        "download_format": "unarchived",
    }

    output_directory = arguments.output_directory.resolve()
    try:
        client = cdsapi.Client()
    except Exception as error:
        raise RuntimeError(f"No se pudo iniciar el cliente CDS para ERA5. Revise ~/.cdsapirc. {error}") from error
    output_directory.mkdir(parents=True, exist_ok=True)

    number_of_days = (arguments.end_date - arguments.start_date).days + 1
    print(f"ERA5 del {arguments.start_date} al {arguments.end_date} UTC, cada {arguments.frequency_hours} h.", flush=True)
    for offset in range(number_of_days):
        day = arguments.start_date + timedelta(days=offset)
        grib_files = {
            product: output_directory / template.format(date=f"{day:%Y%m%d}")
            for product, template in templates.items()
        }
        for grib_file in grib_files.values():
            if grib_file.exists() or grib_file.is_symlink():
                raise FileExistsError(f"ERA5 {day}: ya existe {grib_file}. Elija otro destino o intervalo.")

        # Los nombres definitivos se reservan para los días con ambas descargas completas.
        with TemporaryDirectory(prefix=".era5-", dir=output_directory) as temporary_directory:
            daily_directory = Path(temporary_directory)
            for product, grib_file in grib_files.items():
                request = {
                    **common_request,
                    "variable": variables[product],
                    "year": [f"{day:%Y}"],
                    "month": [f"{day:%m}"],
                    "day": [f"{day:%d}"],
                }
                if product == "pl":
                    request["pressure_level"] = pressure_levels

                cds_dataset = CDS_DATASETS[product]
                print(f"Descargando {grib_file.name}.", flush=True)
                try:
                    client.retrieve(cds_dataset, request, str(daily_directory / grib_file.name))
                except Exception as error:
                    raise RuntimeError(f"ERA5 {day}: falló la descarga de {grib_file.name} desde {cds_dataset}. {error}") from error

            saved_grib_files = []
            try:
                for grib_file in grib_files.values():
                    grib_file.hardlink_to(daily_directory / grib_file.name)
                    saved_grib_files.append(grib_file)
            except OSError as error:
                for saved_grib_file in saved_grib_files:
                    saved_grib_file.unlink()
                raise RuntimeError(f"ERA5 {day}: no se pudo guardar {grib_file}. {error}") from error
        print(f"Par ERA5 del {day} guardado en {output_directory}.", flush=True)

    print(f"Descarga ERA5 completada: {number_of_days} pares GRIB1 en {output_directory}.")


if __name__ == "__main__":
    try:
        run_download(parse_arguments())
    except (OSError, RuntimeError, ValueError) as error:
        raise SystemExit(str(error)) from error
