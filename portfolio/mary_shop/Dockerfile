FROM python:3.12-slim
WORKDIR /app
COPY bot.py dialogue.py catalog.json ./
ENV SHOP_DB=/data/orders.db PYTHONUNBUFFERED=1
RUN mkdir -p /data
CMD ["python", "bot.py"]
