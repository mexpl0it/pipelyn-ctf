# pipescan, the image scanner the CI runs (player tool, profile `tools`).
FROM pipelyn/base:dev
COPY pipescan.py /usr/local/bin/pipescan
RUN chmod 0755 /usr/local/bin/pipescan && useradd --uid 1001 --create-home runner
USER runner
WORKDIR /home/runner
ENTRYPOINT ["pipescan"]
