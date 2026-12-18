# Pipelyn agent 1.9: installation bundle

For installing a Pipelyn agent on a server in your own network. The agent joins
one compute pool and only ever connects out, to the relay.

## 1. Pull the agent image

Registry: @@LAB_HOST@@:@@PORT_REGISTRY@@ (inside the lab: registry:5000)
Image:    agent/agent:1.9

Read-only pull credential for the agent image:

    username: agent-pull
    password: @@REGISTRY_PULL_PASSWORD@@

    podman login --tls-verify=false @@LAB_HOST@@:@@PORT_REGISTRY@@ -u agent-pull
    podman pull --tls-verify=false @@LAB_HOST@@:@@PORT_REGISTRY@@/agent/agent:1.9

## 2. Get an enrollment token

An Admin of the pool's workspace creates the pool and a one-time token, valid
for 24 hours:

    curl -X POST -H "Authorization: Bearer <admin API key>" \
      http://@@LAB_HOST@@:@@PORT_WEB@@/api/v1/compute/pools/<pool>/enrollment-tokens

## 3. Enroll

In the lab, run agentctl from the lab's folder. It keeps the agent's key in the
`agentctl` volume, so later commands act as the same agent.

    docker compose run --rm agentctl enroll --token pet_... --name my-agent
    docker compose run --rm agentctl whoami

The relay is http://@@LAB_HOST@@:@@PORT_RELAY@@ (inside the lab: proxy:8443).
`agentctl --help` lists the other commands (jobs, lease, secrets, sessions, edits, call).

More: http://@@LAB_HOST@@:@@PORT_WEB@@/docs/compute
