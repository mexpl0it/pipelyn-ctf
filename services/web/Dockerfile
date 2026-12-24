# The Pipelyn GUI, with the lab's docs and the Files page.
# Build context: the repo root, for the files a player may read (build_files.py lists them).
FROM pipelyn/base:dev AS files
RUN pip install Markdown==3.7 Pygments==2.19.1
COPY README.md /repo/
COPY player/templates/ /repo/player/templates/
COPY services/ /repo/services/
COPY services/web/build_files.py /build_files.py
RUN python /build_files.py /repo /files

FROM pipelyn/base:dev
COPY services/web/server.py services/web/build_files.py /app/
COPY services/web/static/ /app/static/
COPY --from=files /files /app/files
USER app
EXPOSE 8080
CMD ["python", "/app/server.py"]
