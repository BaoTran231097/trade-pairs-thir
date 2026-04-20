FROM python:3.11-slim
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY common/ ./common/
COPY module_profit/create_profit.py .

CMD ["python", "create_profit.py"]
