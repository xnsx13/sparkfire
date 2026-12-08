FROM mcr.microsoft.com/playwright/python:v1.65.3-jammy

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SPARKFIRE_DATA=/data \
    TZ=Asia/Shanghai

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY engine ./engine
COPY server ./server
COPY web ./web

RUN mkdir -p /data && chown -R pwuser:pwuser /data /app
USER pwuser

EXPOSE 8899

# 有头 Chromium 跑在 Xvfb 虚拟显示里：抖音对无头浏览器风控极严（二维码不出图），
# 虚拟显示下的有头模式与真实浏览器等价。
CMD ["xvfb-run", "-a", "-s", "-screen 0 1440x1000x24", \
     "python", "-m", "uvicorn", "server.api:app", "--host", "0.0.0.0", "--port", "8899"]
