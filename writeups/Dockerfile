# The writeup site: built once with mkdocs, served as static files on 8001.
# Build context: the repo root.
FROM pipelyn/base:dev AS build
RUN pip install --no-cache-dir mkdocs==1.6.1 mkdocs-material==9.8.3
COPY writeups/ /writeups/
RUN cd /writeups && mkdocs build --strict --site-dir /site \
 && if grep -rlE '<(script|link)[^>]+(src|href)="https?://' /site --include='*.html'; then \
      echo "a page loads assets from the internet" >&2; exit 1; fi

FROM pipelyn/base:dev
COPY --from=build /site /site
COPY writeups/serve.py /srv/serve.py
USER app
EXPOSE 8001
# Serves /site, or a copy with the lab's own name and ports (LAB_HOST, PORT_*).
CMD ["python", "/srv/serve.py"]
