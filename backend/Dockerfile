FROM nvidia/cuda:12.6.3-runtime-ubuntu24.04

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3.12 python3.12-venv python3-pip python3.12-dev \
    build-essential libpq-dev curl && \
    rm -rf /var/lib/apt/lists/* && \
    ln -sf /usr/bin/python3.12 /usr/bin/python

WORKDIR /app

COPY requirements.txt .
RUN python -m pip install --no-cache-dir --break-system-packages -r requirements.txt
RUN python -m pip install --no-cache-dir --break-system-packages \
    torch --index-url https://download.pytorch.org/whl/cu126
RUN PIP_BREAK_SYSTEM_PACKAGES=1 python -m spacy download en_core_web_sm

COPY config.py .
COPY backend/ backend/

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
