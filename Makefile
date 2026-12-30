# Pipelyn CTF. Needs docker (or podman with docker CLI emulation) and compose v2.
DOCKER  ?= docker
COMPOSE ?= docker compose
# Build without buildx bake, so the same path works on Docker and on Podman.
export COMPOSE_BAKE ?= false
# One container at a time: rootless Podman with userns=keep-id can crash its API
# service when compose creates containers in parallel. Costs a few seconds.
export COMPOSE_PARALLEL_LIMIT ?= 1

.PHONY: help env build up down reset test test-host test-classroom writeups writeups-open logs ps \
	classroom classroom-up classroom-down classroom-copies join student-kit test-hosted kali test-kali \
	host host-status host-reset host-down host-writeups test-host-course

help:
	@echo "make up       start the CTF (creates .env with fresh flags on first run)"
	@echo "make down     stop it, keep state"
	@echo "make reset    stop it, wipe all state, start fresh from the seed"
	@echo "make test     fresh stack + every test and writeup, then a fresh lab again"
	@echo "make writeups rebuild the writeup site after editing writeups/docs/"
	@echo "make writeups-open  open the writeup site of a class's lab, after the session"
	@echo "make kali     a Kali box inside the lab; make kali SSH=kali@<address> brings the lab to your own Kali"
	@echo "make logs     follow the logs"
	@echo "make ps       show containers"
	@echo
	@echo "Classrooms (see INSTRUCTORS.md):"
	@echo "make classroom TEAMS=12  instructor: a class of 12 teams in classroom/, one file per team"
	@echo "make classroom TEAMS=open  an open scoreboard: players make their own teams"
	@echo "make classroom-up        start the class scoreboard (classroom-down stops it)"
	@echo "make classroom-copies    list who tried another team's flag"
	@echo "make join TEAM=<file>    play this lab as a team of a class (resets the lab)"
	@echo
	@echo "Hosting a course (see INSTRUCTORS.md):"
	@echo "make host TEAMS=12 ADDRESS=<this server>  everything on one server: a lab per team,"
	@echo "                         the scoreboard, a VPN and a kit per team, in course/"
	@echo "make host-status         which labs are up, and who is connected"
	@echo "make host-reset TEAM=3   a fresh lab for team 3 (without TEAM: for every team)"
	@echo "make host-writeups       open the writeups, after the course"
	@echo "make host-down           stop it all, keep the points"
	@echo "make student-kit         the kit for the team that plays on this lab, in student-kit/"

env:
	@sh scripts/init-env.sh

build: env
	@DOCKER="$(DOCKER)" COMPOSE="$(COMPOSE)" sh scripts/check-tools.sh
	$(DOCKER) build -q -t pipelyn/base:dev services/base >/dev/null
	$(COMPOSE) build

up: build
	sh scripts/compose-up.sh $(COMPOSE)
	@COMPOSE="$(COMPOSE)" sh scripts/check-networks.sh --repair
	@sh scripts/wait.sh

down: env
	$(COMPOSE) --profile '*' down --remove-orphans

reset: env
	$(COMPOSE) --profile '*' down -v --remove-orphans
	$(MAKE) up

test-host:
	@sh tests/host/env.sh
	@sh tests/host/commit-queue.sh
	@sh tests/host/writeups.sh
	@sh tests/host/walkthroughs.sh
	@sh tests/host/classroom.sh
	@sh tests/host/student-kit.sh
	@sh tests/host/host.sh
	@sh tests/host/check-tools.sh
	@sh tests/host/writeups-serve.sh
	@sh tests/host/compose-up.sh
	@sh tests/host/wait.sh
	@sh tests/host/ctfd-hub.sh
	@sh tests/host/kali.sh

test: test-host env
	$(COMPOSE) --profile '*' down -v --remove-orphans
	$(MAKE) up
	$(COMPOSE) --profile test build tester
	$(COMPOSE) --profile test run --rm tester
	DOCKER="$(DOCKER)" sh tests/hosted/run.sh
	COMPOSE="$(COMPOSE)" sh tests/classroom/run.sh
	COMPOSE="$(COMPOSE)" DOCKER="$(DOCKER)" sh tests/course/run.sh
	DOCKER="$(DOCKER)" sh tests/upgrade/run.sh
	@echo "Tests passed. Leaving a fresh lab: the tests' players, pools and agents are wiped."
	$(MAKE) reset

# A class scoreboard of two teams next to nothing else; make test runs this too.
test-classroom: env
	$(DOCKER) build -q -t pipelyn/base:dev services/base >/dev/null
	$(COMPOSE) --profile test build tester
	COMPOSE="$(COMPOSE)" sh tests/classroom/run.sh

classroom:
	@sh scripts/classroom.sh new "$(TEAMS)"

classroom-up:
	@COMPOSE="$(COMPOSE)" sh scripts/classroom.sh up

classroom-down:
	@COMPOSE="$(COMPOSE)" sh scripts/classroom.sh down

classroom-copies:
	@COMPOSE="$(COMPOSE)" sh scripts/classroom.sh copies

join:
	@sh scripts/join.sh "$(TEAM)"
	$(MAKE) reset

student-kit:
	@sh scripts/student-kit.sh

# Play from Kali: a box inside the lab, or your own over SSH (scripts/kali.sh).
kali:
	@COMPOSE="$(COMPOSE)" SSH="$(SSH)" sh scripts/kali.sh

# Every writeup, as written, in the Kali box, against the running lab (make reset after it).
test-kali: env
	COMPOSE="$(COMPOSE)" sh tests/kali/run.sh

# A whole course on this server (scripts/host.sh). Run it again to start it again.
host: build
	@COMPOSE="$(COMPOSE)" DOCKER="$(DOCKER)" sh scripts/host.sh up "$(TEAMS)" "$(ADDRESS)"

host-status host-down host-writeups:
	@COMPOSE="$(COMPOSE)" DOCKER="$(DOCKER)" sh scripts/host.sh $(@:host-%=%)

host-reset:
	@COMPOSE="$(COMPOSE)" DOCKER="$(DOCKER)" sh scripts/host.sh reset "$(TEAM)"

# A course of two teams, played over its VPN; next to a lab that runs, if there is one.
test-host-course: build
	$(COMPOSE) --profile test build tester
	COMPOSE="$(COMPOSE)" DOCKER="$(DOCKER)" sh tests/course/run.sh

# Every writeup from a laptop with only the student kit, against the running lab.
test-hosted: env
	$(COMPOSE) --profile test build tester
	DOCKER="$(DOCKER)" sh tests/hosted/run.sh

writeups: env
	$(COMPOSE) up -d --build writeups
	@. ./.env && echo "Writeups: http://$${LAB_HOST:-pipelyn.localhost}:$${PORT_WRITEUPS:-8001}"

# After a session: a class's lab keeps its writeups closed until then (writeups/serve.py).
writeups-open: env
	@rest=$$(grep -v '^WRITEUPS_SITE=' .env) && printf '%s\nWRITEUPS_SITE=open\n' "$$rest" > .env
	$(MAKE) writeups

logs: env
	$(COMPOSE) logs -f --tail 50

ps: env
	$(COMPOSE) ps
