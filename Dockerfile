FROM python:3.12-slim-trixie
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 LOGO_NO_BROWSER=1 STUDIO_BLENDER_REQUIRED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENCV_FOR_THREADS_NUM=1
RUN apt-get update && apt-get install -y --no-install-recommends libpotrace0 libcairo2 libgeos-dev blender && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY . ./
RUN useradd --create-home --uid 10001 studio && chown -R studio:studio /app
USER studio
EXPOSE 10000
CMD ["python", "app.py", "--no-browser"]

