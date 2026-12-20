FROM python:3.12-slim AS media
WORKDIR /build
RUN pip install --no-cache-dir Pillow==12.2.0
COPY prepare_new.py new_photos.json ./
RUN python prepare_new.py

FROM python:3.12-slim
WORKDIR /app
COPY cloud.py bot.py photos.py dialogue.py shopflow.py catalog.json collection.json ./
COPY images/ ./images/
COPY --from=media /build/hi/ ./images/hi/
ENV SHOP_DB=/data/orders.db PYTHONUNBUFFERED=1
RUN mkdir -p /data
CMD ["python", "cloud.py"]
