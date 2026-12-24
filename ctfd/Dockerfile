# CTFd for the Pipelyn CTF: stock CTFd plus the challenge importer. The lab and
# the class scoreboard (ctfd/classroom.yml) both run this image.
# Build context: the repo root.
FROM docker.io/ctfd/ctfd:3.7.7
USER 0
RUN pip install --no-cache-dir PyYAML==6.0.2 && mkdir -p /var/ctfd && chown 1001 /var/ctfd
COPY ctfd/import.py ctfd/copies.py ctfd/challenges.yml ctfd/theme.css ctfd/start.sh /opt/pipelyn-ctfd/
# The walkthroughs: the writeups, and the code that gives them the lab's own addresses. INSTRUCTORS.md
# is the facilitator's guide (/admin/pipelyn/guide).
COPY writeups/docs/*.md /opt/pipelyn-ctfd/writeups/
COPY writeups/serve.py INSTRUCTORS.md /opt/pipelyn-ctfd/
# The story shows the old report from the start kit.
COPY player/templates/old-pentest-report.md /opt/pipelyn-ctfd/
# The flags' names, for an open scoreboard's team files (tokens only, no values).
COPY .env.example /opt/pipelyn-ctfd/env.example
# The team flag types of the class scoreboard, and the open scoreboard's team files.
COPY ctfd/plugin/ /opt/CTFd/CTFd/plugins/pipelyn/
USER 1001
ENTRYPOINT ["sh", "/opt/pipelyn-ctfd/start.sh"]
