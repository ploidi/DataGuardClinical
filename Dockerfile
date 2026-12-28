FROM python:3.14-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DATAGUARD_DB=/data/dataguard.sqlite3
WORKDIR /opt/dataguard
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --system dataguard \
    && useradd --system --gid dataguard dataguard \
    && install -d -m 0700 -o dataguard -g dataguard /data
COPY app ./app
COPY data ./data
USER dataguard
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health', timeout=2).close()"]
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
