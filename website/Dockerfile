# Ambiente web independiente de las herramientas científicas.
FROM mambaorg/micromamba:2.3.3

COPY --chown=$MAMBA_USER:$MAMBA_USER environment.yml /tmp/environment.yml
RUN micromamba create --yes --name metvis3d-web --file /tmp/environment.yml \
    && micromamba clean --all --yes

ENV PATH=/opt/conda/envs/metvis3d-web/bin:$PATH
WORKDIR /workspace/website

# La instalación editable conserva las rutas de configuración y recursos locales.
COPY --chown=$MAMBA_USER:$MAMBA_USER . .
RUN micromamba run --name metvis3d-web python -m pip install --no-build-isolation --no-deps -e .

ENTRYPOINT ["micromamba", "run", "--name", "metvis3d-web"]
CMD ["python", "scripts/run_website.py"]
