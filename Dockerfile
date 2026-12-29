FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1

WORKDIR /app

COPY requirements.txt .

RUN python -m pip install --no-cache-dir --only-binary=:all: -r requirements.txt

COPY app/ ./app/
COPY tests/ ./tests/

RUN python -m app.train

RUN groupadd --gid 10001 aiapp && \
    useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin aiapp

USER aiapp

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=3).close()"

CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]