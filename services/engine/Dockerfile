FROM pipelyn/base:dev
COPY engine/ /app/engine/
COPY lake/ /lake/
USER app
EXPOSE 7000
CMD ["uvicorn", "engine.main:app", "--host", "0.0.0.0", "--port", "7000", "--no-access-log"]
