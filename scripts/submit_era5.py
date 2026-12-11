"""Envía al CDS solicitudes ERA5 por bloques de fechas UTC."""

from __future__ import annotations

import argparse
import fcntl
import json
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml
from cdsapi.api import get_url_key_verify
from ecmwf.datastores import Client
from requests import RequestException


MODEL_CONFIGURATION = Path(__file__).resolve().parents[1] / "config" / "models" / "era5.yaml"
PRODUCTS = ("pl", "sl")
REQUESTS_FILENAME = "solicitudes.json"


def parse_arguments() -> argparse.Namespace:
    """Lee la ventana UTC inclusiva, el dominio opcional y el destino."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-date", required=True, type=date.fromisoformat, help="Primera fecha UTC (AAAA-MM-DD).")
    parser.add_argument("--end-date", required=True, type=date.fromisoformat, help="Última fecha UTC (AAAA-MM-DD).")
    parser.add_argument("--output-directory", type=Path, required=True, help="Carpeta de los GRIB y del registro de solicitudes.")
    parser.add_argument(
        "--area", type=float, nargs=4, metavar=("OESTE", "SUR", "ESTE", "NORTE"),
        help="Dominio en grados. Al omitirlo se usa el dominio del YAML de ERA5.",
    )
    arguments = parser.parse_args()
    if arguments.start_date >= arguments.end_date:
        parser.error("La fecha inicial de ERA5 debe ser anterior a la fecha final.")
    return arguments


def create_cds_client() -> Client:
    """Usa las credenciales CDS de la cuenta configurada para el proyecto."""
    try:
        url, key, verify = get_url_key_verify(None, None, None)
        return Client(url=url, key=key, verify=verify, cleanup=False, maximum_tries=1)
    except Exception as error:
        raise RuntimeError(f"Error al iniciar el cliente CDS para ERA5. Revise ~/.cdsapirc. {error}") from error


def read_requests(requests_file: Path) -> dict:
    """Lee el registro que comparten el envío y la descarga."""
    try:
        record = json.loads(requests_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise RuntimeError(f"ERA5: no se pudo leer el registro de solicitudes {requests_file}. {error}") from error
    if not isinstance(record, dict) or not isinstance(record.get("jobs"), list) or not record["jobs"]:
        raise ValueError(f"ERA5: el registro {requests_file} carece de una lista de solicitudes.")
    return record


def write_requests(requests_file: Path, requests: dict) -> None:
    """Guarda las solicitudes completas y los IDs recibidos hasta el momento."""
    with TemporaryDirectory(prefix=".era5-", dir=requests_file.parent) as directory:
        temporary_file = Path(directory) / requests_file.name
        temporary_file.write_text(json.dumps(requests, indent=2) + "\n", encoding="utf-8")
        temporary_file.replace(requests_file)


def plan_blocks(
    client: Client, start_date: date, end_date: date, selection: dict, file_template: str
) -> list[dict]:
    """Divide por días UTC si algún producto supera el límite estimado por CDS."""
    planned_jobs = []
    block_start = start_date
    maximum_days = (end_date - start_date).days + 1

    while block_start <= end_date:
        block_days = min(maximum_days, (end_date - block_start).days + 1)
        block_end = block_start + timedelta(days=block_days - 1)
        if (block_start.year, block_start.month) == (block_end.year, block_end.month):
            dates = {
                "year": [f"{block_start:%Y}"],
                "month": [f"{block_start:%m}"],
                "day": [f"{day:02d}" for day in range(block_start.day, block_end.day + 1)],
            }
        else:
            # Un rango exacto evita cruzar las listas de años, meses y días.
            dates = {"date": f"{block_start.isoformat()}/{block_end.isoformat()}"}

        block_jobs = []
        days_within_limit = block_days
        for product, settings in selection.items():
            dataset = settings["dataset"]
            request = {**settings["request"], **dates}
            context = f"ERA5 {product} del {block_start} al {block_end} UTC"
            try:
                estimate = client.estimate_costs(dataset, request)
            except (RequestException, RuntimeError) as error:
                raise RuntimeError(f"{context}: falló la estimación de {dataset}. {error}") from error

            cost, limit = estimate["cost"], estimate["limit"]
            if cost > limit:
                allowed_days = int((block_days * limit) // cost)
                if allowed_days == 0:
                    raise ValueError(f"{context}: un día completo supera el límite de {limit:g} campos en {dataset}.")
                days_within_limit = min(days_within_limit, allowed_days)

            block_jobs.append({
                "product": product,
                "dataset": dataset,
                "start_date": block_start.isoformat(),
                "end_date": block_end.isoformat(),
                "request": request,
                "filename": file_template.format(start=block_start, end=block_end, product=product),
                "request_id": None,
                "submission_started": False,
            })

        if days_within_limit < block_days:
            maximum_days = days_within_limit
            continue

        planned_jobs.extend(block_jobs)
        block_start = block_end + timedelta(days=1)

    return planned_jobs


def run_submit(arguments: argparse.Namespace) -> None:
    """Lee la selección, planifica los pares y registra cada ID al enviar."""
    try:
        configuration = yaml.safe_load(MODEL_CONFIGURATION.read_text(encoding="utf-8"))
        download = configuration["download"]
        west, south, east, north = arguments.area if arguments.area is not None else download["area"]
        time_step = download["time_step_hours"]
        pressure_levels = [str(level) for level in sorted(download["pressure_levels"], reverse=True)]
        variables = {product: [] for product in PRODUCTS}
        for field in configuration["selected_variables"].values():
            variables[field["source"]].append(field["cds_name"])
        datasets = {product: download["datasets"][product] for product in PRODUCTS}
        file_template = download["file_template"]
        product_type = download["product_type"]
    except (OSError, yaml.YAMLError, KeyError, TypeError, ValueError) as error:
        raise RuntimeError(f"ERA5: no se pudo leer la selección en {MODEL_CONFIGURATION}. {error}") from error

    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError(f"Dominio de ERA5 inválido (oeste, sur, este, norte): {west}, {south}, {east}, {north}.")
    if time_step != 1:
        raise ValueError(f"ERA5 requiere una cadencia horaria en la sección download de {MODEL_CONFIGURATION}.")
    if not pressure_levels or not all(variables.values()):
        raise ValueError(f"Faltan niveles o variables de ERA5 en {MODEL_CONFIGURATION}.")

    # El CDS recibe la extensión en el orden norte, oeste, sur y este.
    common_request = {
        "product_type": [product_type],
        "time": [f"{hour:02d}:00" for hour in range(0, 24, time_step)],
        "area": [north, west, south, east],
        "data_format": "grib",
        "download_format": "unarchived",
    }
    selection = {}
    for product in PRODUCTS:
        request = {**common_request, "variable": sorted(variables[product])}
        if product == "pl":
            request["pressure_level"] = pressure_levels
        selection[product] = {"dataset": datasets[product], "request": request}

    output_directory = arguments.output_directory.resolve()
    output_directory.mkdir(parents=True, exist_ok=True)
    requests_file = output_directory / REQUESTS_FILENAME
    window = {
        "start_date": arguments.start_date.isoformat(),
        "end_date": arguments.end_date.isoformat(),
        "selection": selection,
    }

    # Un único proceso puede registrar envíos para el mismo destino.
    with (output_directory / ".solicitudes.lock").open("a") as lock_file:
        try:
            fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError(f"ERA5: ya hay otro envío en curso en {output_directory}.") from error

        client = None
        if requests_file.exists():
            record = read_requests(requests_file)
            if record.get("window") != window:
                raise ValueError(f"ERA5: {requests_file} corresponde a otra selección. Use otro destino.")
        else:
            client = create_cds_client()
            jobs = plan_blocks(client, arguments.start_date, arguments.end_date, selection, file_template)
            filenames = [job["filename"] for job in jobs]
            if len(set(filenames)) != len(jobs):
                raise ValueError(f"ERA5: la plantilla de archivos genera destinos repetidos en {output_directory}.")
            for filename in filenames:
                grib_file = output_directory / filename
                if grib_file.exists() or grib_file.is_symlink():
                    raise FileExistsError(f"ERA5: ya existe {grib_file}. Use otro destino.")
            record = {"window": window, "jobs": jobs}
            write_requests(requests_file, record)

        for job in record["jobs"]:
            context = f"ERA5 {job['product']} del {job['start_date']} al {job['end_date']} UTC"
            if job["request_id"]:
                print(f"{context}: ya enviado. ID {job['request_id']}.", flush=True)
                continue
            if job["submission_started"]:
                raise RuntimeError(f"{context}: el envío anterior quedó sin ID. Revise «Your requests» del CDS.")
            if client is None:
                client = create_cds_client()

            # La consulta pudo llegar al CDS antes de perderse la respuesta con el ID.
            job["submission_started"] = True
            write_requests(requests_file, record)
            try:
                remote = client.submit(job["dataset"], job["request"])
            except (RequestException, RuntimeError) as error:
                raise RuntimeError(f"{context}: falló el envío a {job['dataset']}. {error}") from error
            job["request_id"] = remote.request_id
            write_requests(requests_file, record)
            print(f"{context}: solicitud enviada. ID {remote.request_id}.", flush=True)

    print(f"Registro de solicitudes ERA5: {requests_file}")


if __name__ == "__main__":
    try:
        run_submit(parse_arguments())
    except (OSError, RuntimeError, ValueError) as error:
        raise SystemExit(str(error)) from error
