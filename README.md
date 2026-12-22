# Pipelyn CTF

Pipelyn is a fictional SaaS data platform with a few leaks. You are **Mila de Vries**, a
Builder in the Marketing workspace of the customer **Brouwerij Hoppa**. Starting from her
account, an old API key in her notes and the source code of the platform, you work your way
from small authorization slips to the salary data of another department.

It is a whitebox CTF for security students (roughly HTB Easy to Medium): eleven challenges,
each based on a finding from a real penetration test, plus a final chain. Every challenge has
a control that behaves correctly next to the bug, so the skill you practise is telling normal
behaviour from abnormal behaviour, and showing the difference.

> **Deliberately vulnerable.** Run it on your own machine, in a closed lab, or for a course on
> servers that only your students reach through a VPN ([Hosting a course](#hosting-a-course)).
> Never on a server that the internet can reach. All names, companies, data and secrets are
> made up.

## Requirements

- Docker with Compose v2, **or** Podman 4+ with `docker-compose` and the Podman API socket
  (`systemctl --user start podman.socket`)
- `make`, `sh` and `curl`; the writeups' commands also use `jq` and `tar`
- About 1 GB of free memory

Nothing in the stack talks to the internet once the images are built.

## Start

```sh
make up
```

The first run creates `.env` with fresh flags and secrets for your instance, builds the
images and starts everything. Later runs keep your `.env`; settings that a newer version of
the CTF adds are appended to it. After updating to a newer version, press **Reset lab** once
(or run `make reset`): seed data that the new version adds only arrives with a reset. Then:

1. Open <http://pipelyn.localhost:8080> and press **Sign in as Mila** (or use her password).
2. Read her notes in `player/generated/notes-mila.md`. Her password is there, and so is the
   flag of the Welcome challenge. Next to them is `cell-values.yaml`, an excerpt of the
   platform's Helm values, and `agent-bundle.md`, the installation bundle for Pipelyn's agent.
3. Open the scoreboard at <http://pipelyn.localhost:8000>, register an account and submit the
   Welcome flag. Its points pay for a first hint.

| Command | What it does |
|---|---|
| `make up` | Start the CTF (keeps your progress) |
| `make down` | Stop it, keep state |
| `make reset` | Wipe all state and start fresh from the seed |
| `make logs` | Follow the logs |
| `make test` | Instructors: fresh stack, every control test, solve script and writeup, then a fresh lab again (about three minutes; wipes progress) |
| `make writeups` | Rebuild the writeup site after editing `writeups/docs/` |
| `make join TEAM=<file>` | Play this lab as a team of a class, with the team file from the instructor (see [Classrooms](#classrooms); resets the lab) |
| `make classroom TEAMS=<n>` | Instructors: make a class, then `make classroom-up` (see [Classrooms](#classrooms); `TEAMS=open` for [an open scoreboard](#an-open-scoreboard)) |
| `make student-kit` | Instructors: the kit for the team that plays on this lab from its own laptops (see [Hosting a course](#hosting-a-course)) |

The **Lab** strip at the bottom of Pipelyn shows the lab clock and who you are signed in as.
**Reset lab** puts the platform data back to its starting state without restarting anything.

## Ports

Everything listens on loopback only (`127.0.0.1` and `::1`). Use the name
`pipelyn.localhost`: every `*.localhost` name points at your own machine, with no hosts-file
setup. If a tool cannot resolve it, use `127.0.0.1` instead.

| Port | Service |
|---|---|
| 8080 | Pipelyn (web app and API) |
| 8443 | Relay for canvas sessions |
| 5000 | Container registry |
| 2222 | SFTP |
| 9000 | Request catcher: see what reaches it at <http://pipelyn.localhost:9000> |
| 8000 | CTFd scoreboard |
| 8001 | Writeups (spoilers: each page is a walkthrough in CTFd) |

## Scoreboard and writeups

**CTFd** at <http://pipelyn.localhost:8000> holds the challenges, their hints (paid for with
points) and the scoreboard. Players register their own account. Challenges open in order: each
one after the challenge it builds on, and Payday after Tailored Spec. The board follows the
story, and a locked challenge shows which challenge opens it. After a challenge's three hints
comes its **walkthrough**: unlocking it costs three quarters of the challenge's points (as much
as hints 2 and 3 together, `walkthrough_cost` in `ctfd/challenges.yml`) and gives the link to
its writeup page, and the scoreboard has a column with each player's number of walkthroughs.
CTFd only unlocks what a player can pay from their score, so the first walkthrough comes after a
solved challenge or two. The texts and hints live in `ctfd/challenges.yml`; every time CTFd
starts it syncs them, with this instance's flags from `.env`. The admin account is `admin`, with
`CTFD_ADMIN_PASSWORD` from `.env` (change it there and restart CTFd to change it).

The **writeups** are spoilers. They run with the lab at <http://pipelyn.localhost:8001>, so the
walkthroughs in CTFd always open; the site itself has no login (and the pages are in the repo),
so the scoreboard only counts players who go through CTFd. Each page starts with the challenge's
hints, one at a time, and then reads like a finding in a pentest report: a finding card with
severity, CWE and OWASP category, the code that decides, the normal behaviour, every step of the
exploit as commands with their responses, how a defender would spot the attack, a fix as a diff,
and references. The pages are in `writeups/docs/` (`make writeups` rebuilds the site after an
edit), and `make test` runs every page's commands against a fresh lab, so they keep working when
the code changes; a defender's command must also find the attack the page just made.

`pipelyn.localhost` is your own machine, so a full port scan of it also finds whatever else
you run locally. Scan the lab's ports: `nmap -sV -p 8080,8443,5000,2222,9000 pipelyn.localhost`
(add `PORT_OFFSET` to each port if you set one).

Pipelyn has its own product docs at <http://pipelyn.localhost:8080/docs>, including a lab
guide with every address above.

## Tools

Player tools run as containers next to the lab with `docker compose run --rm <tool>`. They
sit on their own network and reach the lab the way you do, through the published ports.
Inside that network the registry is `registry:5000` and the relay is `proxy:8443`.

| Tool | What it is |
|---|---|
| `scanner` | `pipescan`, the image scanner the CI runs, with the CI's scanner account. Try `docker compose run --rm scanner image --help`. |
| `agentctl` | The agent's command line: enroll with an enrollment token, then make signed requests to the relay. It keeps the agent's key in the `agentctl` volume. Try `docker compose run --rm agentctl --help`. |

## Rules

- Flags look like `PIPE{...}` and differ per instance, so a flag from someone else's
  writeup won't work on yours.
- Only attack the Pipelyn stack. No denial of service: if something breaks, use
  **Reset lab** or `make reset`.
- You get the source of `api`, `agent` and `engine`. Reading it is part of the game.

## Classrooms

Every player or team runs their own lab on their own machine: their own flags, their own Mila
and their own request catcher, so nobody sees anyone else's work. One machine runs one lab. The
project name (`pipelyn`) and the cell's addresses are fixed, so a second copy started on the same
machine takes over the first one's containers instead of running next to it. `PORT_OFFSET` and
`LAB_HOST` only move a lab out of the way of other software on the machine.

**Classroom mode** gives a class one scoreboard while every team keeps its own lab:

| Who | Command | What happens |
|---|---|---|
| Instructor | `make classroom TEAMS=12` | Makes `classroom/` (git-ignored, only you can read it): `team-01.env` to `team-12.env`, each with that team's own flags and team password, and `scoreboard.env` for you. |
| Instructor | `make classroom-up` | Starts the class scoreboard: a CTFd in teams mode with the twelve teams, run as its own project (`pipelyn-class`), with or without a lab next to it. The admin password is in `scoreboard.env`. |
| Team | `make join TEAM=team-03.env` | Puts the team's flags into the lab's `.env` and resets the lab. |
| Team | | Registers on the class scoreboard, joins `team-03` with the password from the file, attacks its own lab and submits the flags on the scoreboard. |
| Instructor | `make classroom-copies` | Lists who tried another team's flag. The scoreboard accepts a flag only from the team it belongs to. |
| Instructor | `make classroom-down` | Stops the scoreboard and keeps its state. |

The class scoreboard has the lab's challenges, hints, walkthroughs and board. It ranks the
teams and counts their walkthroughs, and a walkthrough link opens the writeups of the team's own
lab.

The lab runs on the team's own machine, so a team can read its own flags there (the team file,
`.env`, the containers) without solving anything. Classroom mode stops flags handed on between
teams; it does not turn the scoreboard into an exam. CTFd's solve times show a team that submits
everything at once.

By default the scoreboard listens on localhost only, at `http://scoreboard.localhost:8100`. That is
enough to try classroom mode on one machine: `make classroom TEAMS=2`, `make classroom-up`, then
`make join TEAM=classroom/team-01.env`. For a class, make it with your address on the classroom
network: `make classroom TEAMS=12 CLASS_BIND=192.168.1.10`, and the team files name
`http://192.168.1.10:8100`. Only the scoreboard listens there; every lab stays on its own machine's
localhost. The scoreboard never listens on every address (`0.0.0.0`). `CLASS_PORT` moves it, and
`CLASS_URL` sets the address the team files name when the scoreboard has a name of its own.

`make join` refuses a team file that sets anything but the flags and the class settings, so a
team file cannot move a lab, open it to a network or change its secrets. To start a new class,
stop the scoreboard and wipe its state (`sh scripts/classroom.sh compose down -v`), then delete
`classroom/`.

Players can also share one lab, with `BIND_ADDR` set on a closed classroom network, but then they
share Mila's account and the flags, and the request catcher shows every player's exfiltrated
data, flags included, to everyone. Never bind the lab to a network that reaches the internet.

## An open scoreboard

For players you do not know beforehand, such as a meetup or anyone online: they make their own
teams on one shared scoreboard, and each plays on a lab on their own machine.

| Who | Command | What happens |
|---|---|---|
| Host | `make classroom TEAMS=open` | Makes `classroom/scoreboard.env` with the secret every team's flags are worked out from. There are no team files. |
| Host | `make classroom-up` | Starts the scoreboard: CTFd in teams mode, where players make their own teams. |
| Player | Register, make a team (or join one with the password its maker gives you) | Teams of one are fine. |
| Player | **Download your team's file** (a link on the front page, `/pipelyn/team-file`) | The team's own flags, worked out from the secret and the team. Every member gets the same file. |
| Player | `make join TEAM=pipelyn-<team>.env` | Puts the team's flags into the lab's `.env` and resets the lab. |
| Host | `make classroom-copies` | Lists who tried another team's flag. |

The players download their own flags, so the board is an honour system: it shows how far
everyone got, but it cannot stop a player who submits the flags straight from the file. CTFd's
solve times show a team that submits everything at once.

To put it online, run it on a server with HTTPS in front. With Caddy, for example:
`make classroom TEAMS=open CLASS_URL=https://scoreboard.example.org`, `make classroom-up`,
and a Caddyfile of `scoreboard.example.org { reverse_proxy 127.0.0.1:8100 }`. Only the
scoreboard goes online: it is plain CTFd, and the labs stay on the players' machines. Behind a
second proxy CTFd sees every player at that proxy's address, so its limit of 10 sign-ups or
logins per 5 seconds is shared by all players.

## Hosting a course

Your students play from their own laptops and nobody installs Docker: you host one lab per team,
and a class scoreboard. The labs are reachable only by your students, through a VPN. The lab is
deliberately vulnerable: it hands out passwords that let anyone who reaches it upload files to
it, so a lab open to the internet is abused within hours. `make up` refuses to listen on every
address or on a public one. It accepts loopback and private ranges: `10.0.0.0/8`, `172.16.0.0/12`,
`192.168.0.0/16` and `100.64.0.0/10` (Tailscale's), and for IPv6 `::1` or `fc00::/7`.

| Machine | Runs | Reached by |
|---|---|---|
| One VM per team: 2 GB memory, 2 vCPUs, 20 GB disk | One lab (about 250 MB of memory at rest) | That team's students, over the VPN |
| One small VM | The class scoreboard | Every student, over the VPN |
| A VPN server (WireGuard, or Tailscale or Headscale) | | Your students and the VMs |

Every lab has the same name, here `pipelyn.lab`, and each team points that name at its own
VM. Then the scoreboard's challenges, the walkthrough links and the writeups name the right lab
for every team.

1. **The VPN first.** Give every VM and every student an address on it. A team's students reach
   their own team's VM (ports 8080, 8443, 5000, 2222, 9000 and 8001) and the scoreboard (8100),
   nothing else. Close everything on the VMs' public addresses except SSH for you.
2. **The scoreboard VM** (VPN address `10.8.0.1` here): clone this repo, then
   `make classroom TEAMS=12 CLASS_BIND=10.8.0.1 CLASS_LAB_HOST=pipelyn.lab` and
   `make classroom-up`. Keep `classroom/` there.
3. **Each team's VM** (team 3 at `10.8.3.1`): clone this repo, run `make env`, and set
   `BIND_ADDR=10.8.3.1` and `LAB_HOST=pipelyn.lab` in `.env`. Copy `classroom/team-03.env` to the
   VM, then run `make join TEAM=team-03.env` and `make student-kit`. The first build downloads
   images; after that the lab needs no internet.
4. **Hand out the kits:** `student-kit/pipelyn-kit-team-03.tar.gz` to team 3. It holds Mila's
   start kit and the source of `api`, `engine` and `agent`. It also has `./scanner` and
   `./agentctl` for the challenges that need the lab's tools, and a README. The README gives the
   lab's addresses, the hosts line that points `pipelyn.lab` at `10.8.3.1`, and the team's name
   and password for the scoreboard. Students run the writeups' commands from the kit's folder,
   with `./scanner` and `./agentctl` in place of `docker compose run --rm scanner` and `agentctl`.
5. **Each night, for a course of several days**, reset every lab: the scoreboard keeps the
   points, the lab starts fresh. As a cron line on each team's VM:
   `0 4 * * * cd ~/pipelyn-ctf && make reset >/dev/null 2>&1`. With rootless Podman, put the
   `DOCKER_HOST` your shell uses at the top of the crontab: cron does not set it.

Students never get the team file or a shell on the VM, so unlike [classroom mode](#classrooms) on
the teams' own machines they cannot read their flags: they have to earn them. `make test` plays
every writeup from a stand-in laptop with only a kit (`tests/hosted/`).

## Podman notes

- Start the API socket first: `systemctl --user start podman.socket`.
- Rootless Podman cannot bind ports below 1024, which is why Pipelyn uses 8080.
- The lab registry (`pipelyn.localhost:5000`) is plain HTTP: Podman needs `--tls-verify=false`
  to log in or pull from it.
- `make` creates containers one at a time (`COMPOSE_PARALLEL_LIMIT=1`): the Podman API
  service can crash when compose creates many containers in parallel with
  `userns = "keep-id"`.
- When an update changes a network, compose recreates it and reconnects the running
  containers, but Podman drops their names on it. `make up` notices and recreates those
  containers (`scripts/check-networks.sh`).
- With `userns = "keep-id"` containers run as your own user by default. The stack is built
  for that: the one service that needs root (SFTP) asks for it.
- Now and then rootless Podman gives a new container an ID mapping without its user, and it
  cannot start ("doesn't map UID 1001"). `make up` and `make classroom-up` notice, create that
  container again on its own, and carry on (`scripts/compose-up.sh`).

## Build status

The CTF was built in five phases. All five are done.

| Phase | Contents | State |
|---|---|---|
| 1 | Platform: API, web app, seed data, control tests | done |
| 2 | Challenges 1–4: registry and scanner, public API, engine and SFTP, scheduler | done |
| 3 | Challenges 5–7: CRM and REST connector, relay, webhook tests and egress filter, request catcher | done |
| 4 | Challenges 8–11 and the final: old cell image, compute pools, agents and jobs, agent-hr, canvas sessions | done |
| 5 | CTFd, writeups, solve scripts | done |
