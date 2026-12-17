# Pipelyn CTF. Needs docker (or podman with docker CLI emulation) and compose v2.
DOCKER  ?= docker
COMPOSE ?= docker compose
# Build without buildx bake, so the same path works on Docker and on Podman.
export COMPOSE_BAKE ?= false

.PHONY: help env build up down reset test test-host logs ps

help:
	@echo "make up       start the CTF (creates .env with fresh flags on first run)"
	@echo "make down     stop it, keep state"
	@echo "make reset    stop it, wipe all state, start fresh from the seed"
	@echo "make test     fresh stack + every control test and solve script"
	@echo "make logs     follow the logs"
	@echo "make ps       show containers"

env:
	@sh scripts/init-env.sh

build: env
	$(DOCKER) build -q -t pipelyn/base:dev services/base >/dev/null
	$(COMPOSE) build

up: build
	$(COMPOSE) up -d
	@sh scripts/wait.sh

down: env
	$(COMPOSE) --profile '*' down --remove-orphans

reset: env
	$(COMPOSE) --profile '*' down -v --remove-orphans
	$(MAKE) up

test-host:
	@sh tests/host/env.sh

test: test-host env
	$(COMPOSE) --profile '*' down -v --remove-orphans
	$(MAKE) up
	$(COMPOSE) --profile test build tester
	$(COMPOSE) --profile test run --rm tester

logs: env
	$(COMPOSE) logs -f --tail 50

ps: env
	$(COMPOSE) ps
