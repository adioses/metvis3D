#!/bin/sh
set -eu

cd "${METVIS3D_PROJECT:?Falta METVIS3D_PROJECT en el crontab.}"
: "${METVIS3D_ENVS:?Falta METVIS3D_ENVS en el crontab.}"

case "${1-}" in
    web)
        shift
        exec "$METVIS3D_ENVS/metvis3d-web/bin/python" website/scripts/run_website.py "$@" \
            >> website/logs/metvis3d-web.log 2>&1
        ;;
    met3d)
        animation_env="$METVIS3D_ENVS/metvis3d"
        export PATH="$animation_env/bin:${PATH:-/usr/bin:/bin}"
        exec "$animation_env/bin/python" scripts/automatization_met3D_batch.py \
            >> outputs/met3d/batch-cron.log 2>&1
        ;;
    *)
        printf '%s\n' 'Indique web o met3d como tarea de cron.' >&2
        exit 2
        ;;
esac
