# The AccessLayer API with its document worker, ready for Render or any host
# that runs containers. Documents and the database go in ACCESSLAYER_DATA_DIR,
# which must be a persistent disk.
#
#   docker build -t accesslayer-api services/api
#   docker run -p 8000:8000 -v accesslayer-data:/var/data accesslayer-api
FROM python:3.12-slim

# OpenCV, used by text recognition in figures, needs these.
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 sqlite3 \
 && rm -rf /var/lib/apt/lists/*

# The same layout as the repository: settings look for the repository root
# three folders above the package.
WORKDIR /srv/accesslayer/services/api
COPY pyproject.toml ./
COPY accesslayer ./accesslayer
RUN pip install --no-cache-dir ".[ocr]" \
 # Fetch the text-recognition models now, not on the first upload.
 && python -c "from rapidocr import RapidOCR; RapidOCR()" \
 && accesslayer-user --help >/dev/null

ENV ACCESSLAYER_DATA_DIR=/var/data \
    PYTHONUNBUFFERED=1 \
    PORT=8000
EXPOSE 8000

CMD ["sh", "-c", "exec uvicorn accesslayer.api.app:app --host 0.0.0.0 --port ${PORT}"]
