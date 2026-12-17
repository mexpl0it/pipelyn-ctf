FROM pipelyn/base:dev
COPY server.py /app/server.py
COPY static/ /app/static/
USER app
EXPOSE 8080
CMD ["python", "/app/server.py"]
