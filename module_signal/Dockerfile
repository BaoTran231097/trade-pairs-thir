FROM python:3.11-slim
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY common/ ./common/
COPY module_signal/create_signal.py .

CMD ["python", "create_signal.py"]
