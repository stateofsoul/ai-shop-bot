FROM python:3.12-slim
WORKDIR /app
COPY cloud.py bot.py photos.py dialogue.py shopflow.py catalog.json collection.json ./
COPY images/ ./images/
ENV SHOP_DB=/data/orders.db PYTHONUNBUFFERED=1
RUN mkdir -p /data
CMD ["python", "cloud.py"]
