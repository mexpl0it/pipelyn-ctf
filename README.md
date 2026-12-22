# Pipelyn CTF

Pipelyn is a fictional SaaS data platform with a few leaks. You are **Mila de Vries**, a
Builder in the Marketing workspace of the customer **Brouwerij Hoppa**. Starting from her
account, an old API key in her notes and the source code of the platform, you work your way
from small authorization slips to the salary data of another department.

It is a whitebox CTF for security students (roughly HTB Easy to Medium): eleven challenges,
each based on a finding from a real penetration test, plus a final chain. Every challenge has
a control that behaves correctly next to the bug, so the skill you practise is telling normal
behaviour from abnormal behaviour, and showing the difference.

> **Deliberately vulnerable.** Run it on your own machine or in a closed lab only, never on
> a server that is reachable from the internet. All names, companies, data and secrets are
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

Pipelyn is one lab per player or team, each on their own machine: their own flags and their own
CTFd. Any number of people can play at the same time and nobody sees anyone else's work, but
there is no scoreboard across labs: each CTFd only knows its own lab's flags.

One machine runs one lab. The project name (`pipelyn`) and the cell's addresses are fixed, so a
second copy started on the same machine takes over the first one's containers instead of running
next to it. `PORT_OFFSET` and `LAB_HOST` move a lab out of the way of other software on the
machine: every port shifts by the offset.

Players can share one lab, with `BIND_ADDR` set on a closed classroom network, but then they
share Mila's account and the flags, and the request catcher shows every player's exfiltrated
data, flags included, to everyone. Never bind the lab to a network that reaches the internet.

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

## Build status

The CTF was built in five phases. All five are done.

| Phase | Contents | State |
|---|---|---|
| 1 | Platform: API, web app, seed data, control tests | done |
| 2 | Challenges 1–4: registry and scanner, public API, engine and SFTP, scheduler | done |
| 3 | Challenges 5–7: CRM and REST connector, relay, webhook tests and egress filter, request catcher | done |
| 4 | Challenges 8–11 and the final: old cell image, compute pools, agents and jobs, agent-hr, canvas sessions | done |
| 5 | CTFd, writeups, solve scripts | done |
