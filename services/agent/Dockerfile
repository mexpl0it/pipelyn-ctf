# The Pipelyn agent (agent.run) and its CLI (agentctl), with the engine it runs jobs on.
# Build context: the repo root.
FROM pipelyn/base:dev AS agent
COPY services/agent/agent/ /app/agent/
COPY services/engine/engine/ /app/engine/
RUN mkdir -p /state && chown app /state
WORKDIR /app
USER app
CMD ["python", "-m", "agent.run"]
