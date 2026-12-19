"""Instalar el arranque web y el lote Met.3D en el crontab de la cuenta."""

import argparse
import os
import pwd
import shlex
import subprocess
from pathlib import Path
from string import Template

CRON_BEGIN = b"# BEGIN metvis3d"
CRON_END = b"# END metvis3d"
PREVIOUS_WEB_MARKER = b" # metvis3d-web"


def cron_path(path):
    """Proteger una ruta para que cron y la shell conserven sus caracteres."""
    value = str(path)
    if "\n" in value or "\r" in value:
        raise ValueError("Las rutas de arranque por cron requieren un nombre sin saltos de línea.")
    return shlex.quote(value).replace("\\", "\\\\").replace("%", "\\%")


def cron_value(path):
    """Escribir una ruta literal como valor de una variable del crontab."""
    value = str(path)
    if "\n" in value or "\r" in value:
        raise ValueError("Las rutas de las tareas de cron requieren un nombre sin saltos de línea.")
    if value == value.rstrip():
        return value
    quote = "'" if '"' in value else '"'
    if quote in value:
        raise ValueError(f"La ruta contiene ambos tipos de comillas y no se puede registrar en cron: {path}.")
    return f"{quote}{value}{quote}"


def update_crontab(current, entry, website_root):
    """Actualizar el bloque del proyecto y migrar su entrada web anterior."""
    project = cron_path(website_root.parent)
    previous_log = cron_path(website_root / ".local/metvis3d-web.log")
    previous_starts = tuple(f"@reboot (cd {path} && exec ".encode() for path in (project, f"'{project}'"))
    previous_ends = tuple(f") >> {path} 2>&1".encode() for path in (previous_log, f"'{previous_log}'"))

    lines = []
    replaced = False
    in_block = False
    for line in current.splitlines(keepends=True):
        job = line.strip()
        if job == CRON_END and in_block:
            in_block = False
            continue
        if job == CRON_END or (job == CRON_BEGIN and in_block):
            raise ValueError("Los límites del bloque metvis3d en el crontab están incompletos.")
        if in_block:
            continue

        in_block = job == CRON_BEGIN
        managed = job.startswith(b"@reboot ") and job.endswith(PREVIOUS_WEB_MARKER)
        previous = (job.startswith(previous_starts) and job.endswith(previous_ends)
                    and b" website/scripts/run_website.py" in job)
        if in_block or managed or previous:
            if not replaced:
                lines.append(entry)
                replaced = True
        else:
            lines.append(line)
    if in_block:
        raise ValueError("Falta el cierre del bloque metvis3d en el crontab.")

    updated = b"".join(lines)
    if replaced:
        return updated
    if updated and not updated.endswith(b"\n"):
        updated += b"\n"
    return updated + entry


def install_crontab(website_root, entry):
    """Registrar las tareas del proyecto en el crontab de la cuenta actual."""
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
    (website_root / "logs").mkdir(exist_ok=True)
    (website_root.parent / "outputs/met3d").mkdir(parents=True, exist_ok=True)
    if updated != existing:
        result = subprocess.run(["crontab", "-"], input=updated, capture_output=True, env=environment)
        if result.returncode:
            error = result.stderr.decode(errors="replace").strip()
            raise SystemExit(f"No se pudo instalar el crontab de {user}: {error or result.returncode}.")
    print(f"Tareas registradas para {user}. Web al arrancar y lote Met.3D a las 10:00 y 12:30.")


def prepare_crontab(config_path=None):
    """Detectar los ambientes del despliegue y registrar el crontab."""
    website_root = Path(__file__).resolve().parents[1]
    conda_prefix = os.environ.get("CONDA_PREFIX")
    if not conda_prefix or Path(conda_prefix).name != "metvis3d-web":
        raise ValueError("Active el ambiente Conda metvis3d-web antes de preparar el crontab.")
    environments_directory = Path(conda_prefix).absolute().parent
    for environment_name in ("metvis3d-web", "metvis3d"):
        python_executable = environments_directory / environment_name / "bin/python"
        if not python_executable.is_file() or not os.access(python_executable, os.X_OK):
            raise ValueError(f"No se encontró el Python ejecutable de {environment_name} en {python_executable}.")

    # El lanzador usa su configuración versionada cuando se omite --config.
    configuration_argument = ""
    if config_path is not None:
        configuration = (website_root / config_path).resolve()
        if not configuration.is_file():
            raise ValueError(f"No se encontró la configuración de la web: {configuration}.")
        configuration_argument = f" --config {cron_path(configuration)}"

    template = Template((website_root / "deploy/crontab").read_text(encoding="utf-8"))
    entry = template.substitute(
        project_directory=cron_value(website_root.parent),
        environments_directory=cron_value(environments_directory),
        configuration_argument=configuration_argument,
    )
    install_crontab(website_root, entry)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Instalar el arranque web y el lote Met.3D en cron.")
    parser.add_argument("--config", type=Path, help="Configuración alternativa relativa a website/ o absoluta.")
    parser.add_argument("--install", action="store_true", help=argparse.SUPPRESS)
    try:
        prepare_crontab(parser.parse_args().config)
    except (OSError, ValueError) as error:
        raise SystemExit(f"No se pudo preparar el crontab: {error}") from error
