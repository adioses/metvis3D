"""Mostrar o instalar el arranque por cron desde el ambiente Conda."""

import argparse
import os
import pwd
import shlex
import subprocess
from pathlib import Path
from string import Template

CRON_MARKER = b" # metvis3d-web"


def cron_path(path):
    """Proteger una ruta para que cron y la shell conserven sus caracteres."""
    value = str(path)
    if "\n" in value or "\r" in value:
        raise ValueError("Las rutas de arranque por cron requieren un nombre sin saltos de línea.")
    return shlex.quote(value).replace("\\", "\\\\").replace("%", "\\%")


def update_crontab(current, entry, website_root):
    """Actualizar la entrada de la web y conservar el resto del crontab."""
    project = cron_path(website_root.parent)
    previous_log = cron_path(website_root / ".local/metvis3d-web.log")
    previous_starts = tuple(f"@reboot (cd {path} && exec ".encode() for path in (project, f"'{project}'"))
    previous_ends = tuple(f") >> {path} 2>&1".encode() for path in (previous_log, f"'{previous_log}'"))

    lines = []
    replaced = False
    for line in current.splitlines(keepends=True):
        job = line.strip()
        managed = job.startswith(b"@reboot ") and job.endswith(CRON_MARKER)
        previous = (job.startswith(previous_starts) and job.endswith(previous_ends)
                    and b" website/scripts/run_website.py" in job)
        if managed or previous:
            if not replaced:
                lines.append(entry)
                replaced = True
        else:
            lines.append(line)
    updated = b"".join(lines)
    if replaced:
        return updated
    if updated and not updated.endswith(b"\n"):
        updated += b"\n"
    return updated + entry


def install_crontab(website_root, entry, log_directory):
    """Registrar una sola entrada de la web en el crontab de la cuenta actual."""
    user = pwd.getpwuid(os.getuid()).pw_name
    environment = {**os.environ, "LC_ALL": "C"}
    try:
        current = subprocess.run(["crontab", "-l"], capture_output=True, env=environment)
    except FileNotFoundError as error:
        raise SystemExit(f"No se pudo ejecutar crontab: {error}.") from error
    if current.returncode:
        error = current.stderr.decode(errors="replace").strip()
        if current.returncode != 1 or error not in (f"no crontab for {user}", f"crontab: no crontab for {user}"):
            raise SystemExit(f"No se pudo leer el crontab de {user}: {error or current.returncode}.")
        existing = b""
    else:
        existing = current.stdout

    updated = update_crontab(existing, entry.encode("utf-8"), website_root)
    log_directory.mkdir(exist_ok=True)
    if updated != existing:
        result = subprocess.run(["crontab", "-"], input=updated, capture_output=True, env=environment)
        if result.returncode:
            error = result.stderr.decode(errors="replace").strip()
            raise SystemExit(f"No se pudo instalar el crontab de {user}: {error or result.returncode}.")
    print(f"Entrada @reboot de Visualizaciones 3D registrada para {user}.")
    print(f"Registro del próximo arranque: {log_directory / 'metvis3d-web.log'}")


def prepare_crontab(config_path=None, install=False):
    """Completar la plantilla con las rutas de la máquina de destino."""
    website_root = Path(__file__).resolve().parents[1]
    conda_prefix = os.environ.get("CONDA_PREFIX")
    if not conda_prefix:
        raise SystemExit("Active el ambiente Conda metvis3d-web antes de preparar el crontab.")
    python_executable = Path(conda_prefix) / "bin" / "python"
    if not python_executable.is_file():
        raise SystemExit(f"No se encontró el Python del ambiente Conda: {python_executable}.")

    # El lanzador usa su configuración versionada cuando se omite --config.
    configuration_argument = ""
    if config_path is not None:
        configuration = (website_root / config_path).resolve()
        if not configuration.is_file():
            raise SystemExit(f"No se encontró la configuración de la web: {configuration}.")
        configuration_argument = f" --config {cron_path(configuration)}"

    log_directory = website_root / "logs"
    template = Template((website_root / "deploy/crontab").read_text(encoding="utf-8"))
    entry = template.substitute(
        project_directory=cron_path(website_root.parent),
        python_executable=cron_path(python_executable),
        configuration_argument=configuration_argument,
        log_file=cron_path(log_directory / "metvis3d-web.log"),
    )
    if install:
        job = next(line for line in entry.splitlines(keepends=True) if line.startswith("@reboot "))
        install_crontab(website_root, job, log_directory)
    else:
        print(entry, end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Preparar la entrada de arranque de Visualizaciones 3D.")
    parser.add_argument("--config", type=Path, help="Configuración alternativa relativa a website/ o absoluta.")
    parser.add_argument("--install", action="store_true", help="Instalar la entrada en el crontab de la cuenta actual.")
    options = parser.parse_args()
    prepare_crontab(options.config, options.install)
