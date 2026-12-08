FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg ca-certificates fontconfig fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir "PyYAML>=6,<7" "Pillow>=10,<12"
WORKDIR /app
COPY . .
RUN useradd --create-home --uid 10002 streamer && mkdir -p /generated && chown streamer:streamer /generated
USER streamer
ENV PYTHONUNBUFFERED=1
CMD ["python", "publisher.py"]
