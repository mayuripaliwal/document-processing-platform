FROM python:3.11-slim
WORKDIR /app
COPY requirements-main.txt .
COPY requirements-worker.txt .
RUN pip install --no-cache-dir -r requirements-main.txt
RUN pip install --no-cache-dir -r requirements-worker.txt
COPY . .
EXPOSE 8000
CMD ["uvicorn","app.main:app", "--host","0.0.0.0","--port","8000"]