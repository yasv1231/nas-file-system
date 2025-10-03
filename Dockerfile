FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y gcc curl && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p uploads data logs

ENV FLASK_APP=app.py
ENV FLASK_ENV=production
ENV SECRET_KEY=docker-secret-key-change-in-production
ENV DATABASE_URL=sqlite:///data/nas_system.db
ENV UPLOAD_FOLDER=/app/uploads

RUN useradd -m -u 1000 nasuser && chown -R nasuser:nasuser /app
USER nasuser

EXPOSE 8080

CMD ["python", "app.py"]
