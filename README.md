# Pipelyn CTF

Pipelyn is a fictional SaaS data platform with a few leaks. Its customer **Brouwerij Hoppa** has an
old pentest report that says all is well, and asks you to look again. Starting from the account of
**Mila de Vries**, a Builder in the Marketing workspace, an old API key in her notes and the source
code of the platform, you work your way from small authorization slips to the salary data of another
department.

It is a whitebox CTF for security students (roughly HTB Easy to Medium): eleven challenges,
each based on a finding from a real penetration test, plus a final chain. Every challenge has
a control that behaves correctly next to the bug, so the skill you practise is telling normal
behaviour from abnormal behaviour, and showing the difference.

> **Deliberately vulnerable.** Run it on your own machine, in a closed lab, or for a course on
> servers that only your students reach through a VPN ([Hosting a course](INSTRUCTORS.md#hosting-a-course)).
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
(or run `make reset`): seed data that the new version adds only arrives with a reset.

Then open the scoreboard at <http://pipelyn.localhost:8000>. Its start page is your hub: it
walks you through the first steps, shows your next challenge, and links everything in the lab.
In short:

1. Sign up on the scoreboard and walk through the story: who asks for the pentest, the old report,
   how Pipelyn works, where everything is, and your goal. It takes a few minutes.
2. Open Pipelyn at <http://pipelyn.localhost:8080> and press **Sign in as Mila** (or use her
   password).
3. Read her notes under **Files** (<http://pipelyn.localhost:8080/files>), or on disk in
   `player/generated/notes-mila.md`. Her password is there, and so is the flag of the Welcome
   challenge. Next to them are `cell-values.yaml`, an excerpt of the platform's Helm values, and
   `agent-bundle.md`, the installation bundle for Pipelyn's agent.
4. Submit the Welcome flag on the scoreboard. Its points pay for a first hint.

| Command | What it does |
|---|---|
| `make up` | Start the CTF (keeps your progress) |
| `make down` | Stop it, keep state |
| `make reset` | Wipe all state and start fresh from the seed |
| `make logs` | Follow the logs |
| `make test` | Instructors: fresh stack, every control test, solve script and writeup, then a fresh lab again (about three minutes; wipes progress) |
| `make writeups` | Rebuild the writeup site after editing `writeups/docs/` |
| `make writeups-open` | Open the writeup site on a lab that keeps it closed, after a class |
| `make join TEAM=<file>` | Play this lab as a team of a class, with the team file from the instructor (resets the lab; see [INSTRUCTORS.md](INSTRUCTORS.md#classrooms)) |
| `make classroom TEAMS=<n>` | Instructors: make a class, then `make classroom-up` (`TEAMS=open` for an open scoreboard; see [INSTRUCTORS.md](INSTRUCTORS.md)) |
| `make student-kit` | Instructors: the kit for the team that plays on this lab from its own laptops (see [INSTRUCTORS.md](INSTRUCTORS.md#hosting-a-course)) |

The **Lab** strip at the bottom of Pipelyn shows the lab clock and who you are signed in as.
**Reset lab** puts the platform data back to its starting state without restarting anything.

## Ports

Everything listens on loopback only (`127.0.0.1` and `::1`). Use the name
`pipelyn.localhost`: every `*.localhost` name points at your own machine, with no hosts-file
setup. If a tool cannot resolve it, use `127.0.0.1` instead.

| Port | Service |
|---|---|
| 8080 | Pipelyn (web app and API), with every file you may read at `/files` |
| 8443 | Relay for canvas sessions |
| 5000 | Container registry |
| 2222 | SFTP |
| 9000 | Request catcher: see what reaches it at <http://pipelyn.localhost:9000> |
| 8000 | CTFd scoreboard |
| 8001 | Writeups (spoilers: CTFd plays them as walkthroughs); closed while the lab plays for a class |

## Scoreboard and writeups

**CTFd** at <http://pipelyn.localhost:8000> holds the challenges, their hints (paid for with
points) and the scoreboard. Its start page walks a player from signing up to their next
challenge, and its menu leads to the challenges, the scoreboard, the files and the lab guide.
Players sign up with their own account. Before the challenges open, each player walks through a
short story once (`story_first` in `ctfd/challenges.yml` switches it off). Challenges open in order: each one after the challenge it builds on,
and Payday after Tailored Spec. The board follows the story, and a locked challenge shows which
challenge opens it.

Every challenge has three hints, each more concrete: hint 1 says where to look, hint 2 what is
wrong there, and hint 3 the move that exploits it. They cost 10, 25 and 50% of the challenge's
points, paid from the player's score.

The **walkthrough** is the last resort: it plays the whole challenge one step at a time, with why
you do something, the command, an example of the answer, and what that answer tells you. Opening
it is free, also with a score of 0, but the challenge then counts for 0 points. After your own
solve it costs nothing. The scoreboard has a column with the walkthroughs each player opened
before solving. `walkthrough_points` in `ctfd/challenges.yml` sets how much of the points stays:
0% now, and 100 makes walkthroughs free.

The texts and hints live in `ctfd/challenges.yml`; every time CTFd starts it syncs them, with this
instance's flags from `.env`. The admin account is `admin`, with `CTFD_ADMIN_PASSWORD` from `.env`
(change it there and restart CTFd to change it). Signed in as admin, the menu has **Facilitator**:
every player's progress, who is stuck, how to handle the usual requests during a session, every
walkthrough, and the instructors' guide.

The **writeups** are spoilers. The walkthroughs are made from them: every `###` heading is a step.
They also run as a site with the lab, at <http://pipelyn.localhost:8001>. It has no login, so it stays
closed on a lab that plays for a class or is hosted for others, until `make writeups-open`. The pages
are in the repo too, so the scoreboard only counts players who go through CTFd. Each page starts with the challenge's
hints, one at a time, and then reads like a finding in a pentest report: a finding card with
severity, CWE and OWASP category, the code that decides, the normal behaviour, every step of the
exploit as commands with their responses, how a defender would spot the attack, a fix as a diff,
and references. The pages are in `writeups/docs/` (after an edit, `make writeups` rebuilds the
site and `make up` the walkthroughs), and `make test` runs every page's commands against a fresh lab, so they keep working when
the code changes; a defender's command must also find the attack the page just made.

`pipelyn.localhost` is your own machine, so a full port scan of it also finds whatever else
you run locally. Scan the lab's ports: `nmap -sV -p 8080,8443,5000,2222,9000 pipelyn.localhost`
(add `PORT_OFFSET` to each port if you set one).

Pipelyn has its own product docs at <http://pipelyn.localhost:8080/docs>, including a lab
guide with every address above.

## Files

<http://pipelyn.localhost:8080/files> shows everything you may read, in the browser: Mila's start
kit filled in for this lab, this README, and the source of the API, the engine, the agent and the
scanner with line numbers. The challenges, hints and walkthroughs link to it. It leaves out what
would spoil the game: the seeded HR data, the tests and the writeups.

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

## Running it for a group

To run Pipelyn for a class, a course or a meetup, read [INSTRUCTORS.md](INSTRUCTORS.md). It
helps you pick a setup:

- players on their own machines with one shared scoreboard;
- labs you host for a course, over a VPN;
- an open scoreboard online.

For each setup it says what to do before, on the day, during and after a session. While a
session runs, the scoreboard's **Facilitator** page (sign in as `admin`) shows every player's
progress and who is stuck.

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
