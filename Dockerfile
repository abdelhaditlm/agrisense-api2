FROM python:3.10-slim

WORKDIR /app

# Dépendances système pour LightGBM et SHAP
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Port imposé par Hugging Face Spaces
EXPOSE 7860

CMD ["python", "app.py"]
