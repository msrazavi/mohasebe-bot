FROM docker-mirror.liara.ir/library/python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS builder
WORKDIR /opt/raaheroshan/mohasebe-bot
ENV UV_PYTHON_DOWNLOADS=never UV_NO_CACHE=1
RUN pip install --no-cache-dir uv==0.13.5
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

FROM docker-mirror.liara.ir/library/python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
ENV PATH=/opt/raaheroshan/mohasebe-bot/.venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /opt/raaheroshan/mohasebe-bot
RUN groupadd --gid 10001 bot && useradd --uid 10001 --gid bot --no-create-home bot
COPY --from=builder /opt/raaheroshan/mohasebe-bot/.venv .venv
COPY app app
COPY migrations migrations
RUN chmod -R a+rX app migrations
USER 10001:10001
ENTRYPOINT ["python", "-m", "app"]
CMD ["run"]
