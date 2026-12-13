FROM python:3.15-slim
WORKDIR /app
RUN pip install --no-cache-dir uv==0.13.12
COPY pyproject.toml uv.lock README.md ./
COPY src src
RUN uv sync --locked --no-dev
COPY --chown=10001 data/catalogue.yaml data/error_codes.yaml data/
COPY --chown=10001 data/eval/v1/MANIFEST data/eval/v1/dev.jsonl data/eval/v1/
COPY --chown=10001 kb kb
COPY config config
COPY results/responses.json results/
COPY prompts prompts
ENV TRIAGE_OFFLINE=1 DEMO_HOST=0.0.0.0 HOME=/tmp
USER 10001
EXPOSE 8501
CMD ["/app/.venv/bin/python", "-m", "payroll_triage.demo"]
