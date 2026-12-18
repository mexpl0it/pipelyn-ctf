# The Pipelyn agent (agent.run) and its CLI (agentctl), with the engine it runs jobs on.
# Build context: the repo root.
FROM pipelyn/base:dev AS agent
COPY services/agent/agent/ /app/agent/
COPY services/engine/engine/ /app/engine/
RUN mkdir -p /state && chown app /state
WORKDIR /app
USER app
CMD ["python", "-m", "agent.run"]

# agent-hr: the agent as installed on Hoppa's HR server.
FROM agent AS agent-hr
USER root
COPY services/agent/hr/inbox/ /srv/hr/inbox/
COPY services/agent/hr/ssh_config /srv/customer/.ssh/config
COPY services/agent/hr/start.sh /usr/local/bin/agent-hr-start
RUN chmod 0755 /usr/local/bin/agent-hr-start && chmod 0700 /srv/customer/.ssh \
 && chown -R app /srv/customer /srv/hr
USER app
ENV AGENT_STATE=/state/agent.json
CMD ["sh", "/usr/local/bin/agent-hr-start"]
