# Runs tests/ against the stack along the player's path (through the proxy).
FROM pipelyn/base:dev
RUN apt-get update && apt-get install -y --no-install-recommends curl jq openssh-client \
 && rm -rf /var/lib/apt/lists/*
COPY tests/ /tests/
CMD ["bash", "/tests/run.sh"]
