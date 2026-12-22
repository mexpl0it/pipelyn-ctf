# CTFd for the Pipelyn CTF: stock CTFd plus the challenge importer.
# Build context: the repo root.
FROM docker.io/ctfd/ctfd:3.7.7
USER 0
RUN pip install --no-cache-dir PyYAML==6.0.2 && mkdir -p /var/ctfd && chown 1001 /var/ctfd
COPY ctfd/import.py ctfd/challenges.yml ctfd/theme.css ctfd/start.sh /opt/pipelyn-ctfd/
USER 1001
ENTRYPOINT ["sh", "/opt/pipelyn-ctfd/start.sh"]
