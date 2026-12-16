FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Install system dependencies for OpenCV
RUN apt-get update && apt-get install -y \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
COPY backend/requirements.txt ./backend/requirements.txt

RUN pip install --no-cache-dir dlib-bin face-recognition-models click==8.4.0 pillow==12.2.0 numpy==1.26.4
RUN pip install --no-cache-dir face-recognition --no-deps
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 10000

CMD ["sh", "-c", "gunicorn \"app:create_app()\" --bind 0.0.0.0:${PORT:-10000}"]
