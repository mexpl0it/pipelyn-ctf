FROM pipelyn/base:dev
COPY app/ /app/app/
RUN mkdir -p /data && chown app:app /data
USER app
VOLUME /data
EXPOSE 8000 8081
CMD ["python", "-m", "app.serve"]
