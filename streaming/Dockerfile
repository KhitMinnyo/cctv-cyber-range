FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg ca-certificates && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY publisher.py .
RUN useradd --create-home --uid 10002 streamer
USER streamer
ENV PYTHONUNBUFFERED=1
CMD ["python", "publisher.py"]
