FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# System dependencies for mysqlclient and Pillow
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    pkg-config \
    default-libmysqlclient-dev \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Copy the Django project
RUN mkdir -p /app/static /app/media/products

COPY . .

EXPOSE 8000

# Default command for the built image
CMD ["gunicorn", "ecommerce.wsgi:application", \
     "--bind", "0.0.0.0:8000", \
     "--workers", "3"]