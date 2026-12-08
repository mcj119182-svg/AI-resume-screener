FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN addgroup --system app && adduser --system --ingroup app app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN chown -R app:app /app

USER app

EXPOSE 8000 8501

# 具体启动命令由 docker-compose 覆盖：
#   api: uvicorn ai_screener:app --host 0.0.0.0 --port 8000
#   ui:  streamlit run web_ui.py --server.address=0.0.0.0 --server.port=8501
CMD ["uvicorn", "ai_screener:app", "--host", "0.0.0.0", "--port", "8000"]
