FROM python:3.12-slim AS book
WORKDIR /book
RUN pip install --no-cache-dir --retries 1 --timeout 15 pymupdf==1.26.6 || echo "PDF renderer unavailable"
COPY *.py *.json ./
RUN python book_pages.py

FROM python:3.12-slim
WORKDIR /app
COPY cloud.py bot.py photos.py dialogue.py shopflow.py catalog.json collection.json ./
COPY images/ ./images/
COPY --from=book /book/pages/ ./images/
ENV SHOP_DB=/data/orders.db PYTHONUNBUFFERED=1
RUN mkdir -p /data
CMD ["python", "cloud.py"]
