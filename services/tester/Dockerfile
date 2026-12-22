# Runs tests/ against the stack along the player's path (through the proxy).
FROM pipelyn/base:dev
RUN apt-get update && apt-get install -y --no-install-recommends curl jq openssh-client \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --uid 1001 runner
COPY services/scanner/pipescan.py /usr/local/bin/pipescan
COPY services/agent/agent/ /opt/pipelyn/agent/
RUN chmod 0755 /usr/local/bin/pipescan \
 && printf '#!/bin/sh\nPYTHONPATH=/opt/pipelyn exec python -m agent.ctl "$@"\n' > /usr/local/bin/agentctl \
 && chmod 0755 /usr/local/bin/agentctl
COPY player/templates/ /opt/pipelyn/player-templates/
COPY writeups/docs/ /writeups/
COPY tests/ /tests/
CMD ["bash", "/tests/run.sh"]
