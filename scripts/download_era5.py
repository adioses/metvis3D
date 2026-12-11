"""Descarga los archivos GRIB de solicitudes ERA5 ya enviadas al CDS."""

from __future__ import annotations

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from requests import RequestException

from submit_era5 import create_cds_client, read_requests


def run_download(requests_file: Path) -> None:
    """Consulta los IDs registrados y guarda los GRIB de los trabajos listos."""
    requests_file = requests_file.resolve()
    record = read_requests(requests_file)
    output_directory = requests_file.parent
    client = None
    pending = 0

    for job in record["jobs"]:
        request_id = job["request_id"]
        grib_file = output_directory / job["filename"]
        context = f"ERA5 {job['product']} del {job['start_date']} al {job['end_date']} UTC"
        if not request_id:
            raise RuntimeError(f"{context}: falta el ID de la solicitud en {requests_file}.")
        if grib_file.exists() or grib_file.is_symlink():
            if not grib_file.is_file() or grib_file.is_symlink() or grib_file.stat().st_size == 0:
                raise FileExistsError(f"{context} ({request_id}): el destino {grib_file} no es un archivo GRIB completo.")
            print(f"{context}: el archivo {grib_file.name} ya existe.", flush=True)
            continue

        if client is None:
            client = create_cds_client()
        try:
            remote = client.get_remote(request_id)
            status = remote.status
            if status in ("accepted", "running"):
                pending += 1
                print(f"{context} ({request_id}): {status}. Descarga pendiente.", flush=True)
                continue
            if status != "successful":
                detail = remote.json.get("message")
                message = f"El CDS informó el estado {status}."
                raise RuntimeError(f"{message} {detail}" if detail else message)

            result = client.get_results(request_id)
            # El nombre definitivo aparece tras completar la transferencia.
            with TemporaryDirectory(prefix=".era5-", dir=output_directory) as directory:
                temporary_file = Path(directory) / grib_file.name
                result.download(str(temporary_file))
                downloaded_size = temporary_file.stat().st_size
                if not downloaded_size or downloaded_size != result.content_length:
                    raise RuntimeError(
                        f"El archivo contiene {downloaded_size} bytes. "
                        f"El CDS informó un tamaño de {result.content_length} bytes."
                    )
                grib_file.hardlink_to(temporary_file)
        except (OSError, RequestException, RuntimeError) as error:
            raise RuntimeError(f"{context} ({request_id}): no se pudo descargar {grib_file.name}. {error}") from error

        print(f"{context}: guardado {grib_file}.", flush=True)

    if pending:
        print(f"Solicitudes ERA5 pendientes de descarga: {pending}.")
    else:
        print(f"Descarga ERA5 completa: {len(record['jobs'])} archivos en {output_directory}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests", type=Path, required=True, help="JSON creado por submit_era5.py.")
    try:
        run_download(parser.parse_args().requests)
    except (OSError, RuntimeError, ValueError) as error:
        raise SystemExit(str(error)) from error
