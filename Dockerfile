# Cloud Run 用的映像檔（TECH-02）。技術說明：Python 3.13、uvicorn，聽 Cloud Run 給的 PORT。
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TZ=Asia/Taipei
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY fit360 ./fit360
CMD exec uvicorn fit360.web.app:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers --forwarded-allow-ips="*"
