# syntax=docker/dockerfile:1

# Container image for artex-cli.
#
#   docker build -t artex-cli .
#   docker run --rm -e ARTEX_URL -e ARTEX_TOKEN artex-cli tasks list
#
# The package uses only the standard library, so the image is the Python base
# image plus one wheel. PYTHON_VERSION may be 3.12, 3.13 or 3.14.
ARG PYTHON_VERSION=3.14

# ---------------------------------------------------------------- build
FROM python:${PYTHON_VERSION}-alpine AS build

WORKDIR /src
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip wheel --no-cache-dir --no-deps --wheel-dir /wheels .

# -------------------------------------------------------------- runtime
FROM python:${PYTHON_VERSION}-alpine

LABEL org.opencontainers.image.title="artex-cli" \
      org.opencontainers.image.description="Command line tool for the ARTEX penetration testing platform API" \
      org.opencontainers.image.source="https://github.com/zollo/artex-python" \
      org.opencontainers.image.licenses="AGPL-3.0-only"

RUN --mount=type=bind,from=build,source=/wheels,target=/wheels \
    pip install --no-cache-dir --no-index --no-compile /wheels/*.whl \
    && addgroup -S -g 10001 artex \
    && adduser -S -u 10001 -G artex -h /home/artex artex \
    && mkdir /config /work \
    && chown artex:artex /config /work

# `login` saves the session here. Mount a volume on /config to keep it between
# runs. /work is the working directory: mount files the CLI reads or writes.
ENV ARTEX_CONFIG=/config/config.json \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
VOLUME ["/config"]
WORKDIR /work
USER artex

ENTRYPOINT ["artex-cli"]
CMD ["--help"]
