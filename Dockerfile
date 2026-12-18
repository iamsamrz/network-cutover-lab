FROM python:3.14-slim-trixie

LABEL org.opencontainers.image.source="https://github.com/iamsamrz/network-cutover-lab" \
      org.opencontainers.image.description="Offline fictional two-site network cutover replay" \
      org.opencontainers.image.licenses="MIT"

ENV PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates git \
    && rm -rf /var/lib/apt/lists/*
COPY lab.py tools.lock.json LICENSE ./
RUN python -c 'from pathlib import Path; from lab import prepare_tools; prepare_tools(Path("/app/.tools"), False)' \
    && for checkout in /app/.tools/*; do git config --system --add safe.directory "$checkout"; done

WORKDIR /output
USER 10001:10001
ENTRYPOINT ["python", "/app/lab.py", "--offline", "--tools-dir", "/app/.tools"]
