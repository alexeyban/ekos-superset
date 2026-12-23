# EKOS Superset (EKOS RFC 0319): the official image, unmodified, with the EKOS package and three drivers
# installed. Nothing of Superset's own is replaced; scripts/check-no-patches.sh proves it in CI. The package is
# registered from superset_config.py:  from ekos_superset.register import register as FLASK_APP_MUTATOR
ARG SUPERSET_VERSION=6.1.0
FROM apache/superset:${SUPERSET_VERSION}
USER root
COPY requirements/ekos-image.txt /tmp/ekos-image.txt
COPY pyproject.toml /tmp/ekos-superset/pyproject.toml
COPY src /tmp/ekos-superset/src
RUN uv pip install --no-cache --python /app/.venv/bin/python -r /tmp/ekos-image.txt /tmp/ekos-superset \
    && rm -r /tmp/ekos-superset /tmp/ekos-image.txt
USER superset
