FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 LOGO_NO_BROWSER=1 STUDIO_BLENDER_REQUIRED=1
RUN apt-get update && apt-get install -y --no-install-recommends libpotrace0 libcairo2 blender && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY . ./
RUN useradd --create-home --uid 10001 studio && chown -R studio:studio /app
USER studio
EXPOSE 8765
CMD ["python", "app.py", "--no-browser"]
