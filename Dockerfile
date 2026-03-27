# 使用官方 Python 3.11 slim 映像（ortools 需要 3.11+）
FROM python:3.11-slim

# 設定工作目錄
WORKDIR /app

# 複製依賴清單並安裝（利用 Docker layer cache）
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 複製專案程式碼
COPY backend/ ./backend/
COPY frontend/ ./frontend/

# 建立資料庫目錄（掛載 volume 用）
RUN mkdir -p /data

# 設定環境變數預設值（實際部署請透過 -e 或 .env 覆蓋）
ENV DB_PATH=/data/scheduling.db
ENV GEMINI_MODEL=gemini-2.0-flash

# 開放 8000 port
EXPOSE 8000

# 啟動指令
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
