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
- `make`, `sh` and `curl`
- About 1 GB of free memory

Nothing in the stack talks to the internet once the images are built.

## Start

```sh
make up
```

The first run creates `.env` with fresh flags and secrets for your instance, builds the
images and starts everything. Then:

1. Open <http://127.0.0.1:8080> and sign in as Mila.
2. Read her notes in `player/generated/notes-mila.md`. Her password is there, and so is the
   flag of the Welcome challenge.

| Command | What it does |
|---|---|
| `make up` | Start the CTF (keeps your progress) |
| `make down` | Stop it, keep state |
| `make reset` | Wipe all state and start fresh from the seed |
| `make logs` | Follow the logs |
| `make test` | Instructors: fresh stack, run every control test and solve script |

The **Lab** strip at the bottom of Pipelyn shows the lab clock and who you are signed in as.
**Reset lab** puts the platform data back to its starting state without restarting anything.

## Ports

Everything listens on `127.0.0.1` only.

| Port | Service |
|---|---|
| 8080 | Pipelyn (web app and API) |
| 8443 | Relay for canvas sessions |
| 5000 | Container registry |
| 2222 | SFTP |
| 9000 | Request catcher: see what reaches it at <http://127.0.0.1:9000> |
| 8000 | CTFd scoreboard |
| 8001 | Writeups (instructors, `make writeups`) |

Not every service exists yet: see [Build status](#build-status).

## Rules

- Flags look like `PIPE{...}` and differ per instance, so a flag from someone else's
  writeup won't work on yours.
- Only attack the Pipelyn stack. No denial of service: if something breaks, use
  **Reset lab** or `make reset`.
- You get the source of `api`, `agent` and `engine`. Reading it is part of the game.

## Classrooms

Give each player or team their own stack. To run several on one machine, set a different
`PORT_OFFSET` in each copy's `.env` (for example `100`, `200`) and run `make up` again: every
port shifts by that amount. Set `BIND_ADDR` only if you deliberately expose the lab on a
closed classroom network.

## Podman notes

- Start the API socket first: `systemctl --user start podman.socket`.
- Rootless Podman cannot bind ports below 1024, which is why Pipelyn uses 8080.
- Pulling from the lab registry needs `--tls-verify=false`.

## Build status

The CTF is built in five phases.

| Phase | Contents | State |
|---|---|---|
| 1 | Platform: API, web app, seed data, control tests | done |
| 2 | Challenges 1–4 | next |
| 3 | Connectors and challenges 5–7 | |
| 4 | Registry, agents and challenges 8–11 | |
| 5 | CTFd, writeups, solve scripts | |
