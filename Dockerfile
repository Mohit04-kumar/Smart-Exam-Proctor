FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
# The free Render instance cannot run the optional PyTorch/YOLO detector.
ENV DISABLE_YOLO=true

# Install system dependencies for OpenCV
RUN apt-get update && apt-get install -y \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY . .

RUN pip install --no-cache-dir dlib-bin face-recognition-models click pillow numpy
RUN pip install --no-cache-dir face-recognition --no-deps
RUN pip install --no-cache-dir -r requirements.render.txt

EXPOSE 10000

CMD ["sh", "-c", "gunicorn \"app:create_app()\" --bind 0.0.0.0:${PORT:-10000}"]
