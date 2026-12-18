"""Abre o renderiza una animación Met.3D desde un NetCDF estandarizado."""

import argparse
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from animation.met3D.animation import run_animation


def main() -> int:
    """Lee las opciones de preparación y selecciona un modo de trabajo."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path, help="YAML de animación")
    parser.add_argument("--netcdf", required=True, type=Path, help="NetCDF estandarizado")
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--open", action="store_true", help="abre Met.3D y espera su cierre")
    modes.add_argument("--render", action="store_true", help="genera el MP4 y la miniatura configurada")
    modes.add_argument("--frame-hour", type=float, metavar="HORAS", help="exporta un PNG de un plazo nativo")
    parser.add_argument("--keep-temporal", action="store_true", help="conserva los temporales tras el éxito")
    parser.add_argument("--reuse-temporal", action="store_true",
                        help="reutiliza el NetCDF de visualización y las corrientes compatibles")
    args = parser.parse_args()
    mode = "open" if args.open else "render" if args.render else "frame"
    return run_animation(PROJECT_ROOT, args.config, args.netcdf, mode=mode, frame_hour=args.frame_hour,
                         keep_temporal=args.keep_temporal, reuse_temporal=args.reuse_temporal)


if __name__ == "__main__":
    raise SystemExit(main())
