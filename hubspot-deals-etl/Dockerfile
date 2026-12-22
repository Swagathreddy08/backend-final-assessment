FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN groupadd -g 10001 app && useradd -m -u 10001 -g app app && mkdir /state && chown app:app /state
USER app
EXPOSE 5200
CMD ["uvicorn","app:app","--host","0.0.0.0","--port","5200","--workers","1"]
