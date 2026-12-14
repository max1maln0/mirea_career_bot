FROM python:3.12-slim-bookworm AS build
WORKDIR /build
COPY requirements.lock .
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m venv --without-pip /opt/venv && \
    python -m pip --python /opt/venv install --only-binary=:all: -r requirements.lock && \
    python -m pip --python /opt/venv check

FROM python:3.12-slim-bookworm
ENV PATH="/opt/venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN mkdir -m 700 data && chown 10001:10001 data
COPY --from=build /opt/venv /opt/venv
COPY src/mirea_career/ mirea_career/
COPY tools/snapshot.py tools/snapshot.py
USER 10001:10001
RUN python -c "import mirea_career.api.server, mirea_career.bot.__main__"
CMD ["python", "-m", "mirea_career.api", "--container"]
