FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY *.py *.json ./

# Download the fact sheets when the image is built, so the container works offline.
RUN python collect.py

ENTRYPOINT ["python", "assistant.py"]
