FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg tesseract-ocr tesseract-ocr-eng antiword && rm -rf /var/lib/apt/lists/*
COPY requirements*.txt ./
RUN pip install --no-cache-dir -r requirements.txt
ARG HLD_INSTALL_VISION=0
COPY scripts/setup_vision.py /app/setup_vision.py
RUN if [ "$HLD_INSTALL_VISION" = "1" ]; then test -f requirements-vision.txt || { echo "Vision build requires requirements-vision.txt"; exit 1; }; apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/* && pip install --no-cache-dir -r requirements-vision.txt && python /app/setup_vision.py /opt/hld-models; fi
COPY scripts/setup_speakers.py scripts/setup_face.py /app/
RUN python /app/setup_speakers.py /opt/hld-models && python /app/setup_face.py /opt/hld-models/face
ENV HLD_SPEAKER_MODELS=/opt/hld-models HLD_FACE_FILES=/opt/hld-models/face
ENV HLD_FACE_MODEL=/opt/hld-models/face_landmarker.task HLD_POSE_MODEL=/opt/hld-models/pose_landmarker_lite.task
RUN useradd --create-home --uid 10001 tia && chown -R tia:tia /app
COPY --chown=tia:tia app ./app
USER tia
EXPOSE 8000
CMD ["sh","-c","exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
