FROM python:3.11-slim
WORKDIR /app
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY src /app/src
COPY tests /app/tests
RUN mkdir /vault
VOLUME ["/vault"]
EXPOSE 8080
CMD ["python", "-m", "keystill", "--vault", "/vault", "serve", "--port", "8080"]
