# Pipelyn CTF

<!-- github -->
[![License: MIT](https://img.shields.io/badge/license-MIT-1f5c99)](LICENSE)
![Challenges: 11 and a final chain](https://img.shields.io/badge/challenges-11%20%2B%20a%20chain-1f5c99)
![Level: HTB Easy to Medium](https://img.shields.io/badge/level-HTB%20Easy%20to%20Medium-2c7a4b)
![Runs on Docker or Podman](https://img.shields.io/badge/runs%20on-Docker%20or%20Podman-1d2927)
![Deliberately vulnerable](https://img.shields.io/badge/deliberately-vulnerable-b3261e)
<!-- /github -->

Pipelyn is a fictional SaaS data platform with a few leaks. Its customer **Brouwerij Hoppa** has an
old pentest report that says all is well, and asks you to look again. Starting from the account of
**Mila de Vries**, a Builder in the Marketing workspace, an old API key in her notes and the source
code of the platform, you work your way from small authorization slips to the salary data of another
department.

It is a whitebox CTF for security students (roughly HTB Easy to Medium): eleven challenges,
each based on a finding from a real penetration test, plus a final chain. Every challenge has
a control that behaves correctly next to the bug, so the skill you practise is telling normal
behaviour from abnormal behaviour, and showing the difference.

<!-- github -->
![The scoreboard's start page: the steps from signing up to the next challenge, and the links to the lab](.github/screenshots/scoreboard-start.png)
<!-- /github -->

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
git clone https://github.com/mexpl0it/pipelyn-ctf && cd pipelyn-ctf
make up
```

That is all: `make up` checks that Docker is there (and says what to do if not), builds and starts
everything, and ends with the address to open: the scoreboard, <http://pipelyn.localhost:8000>.
**Everything you need is in the browser from there.** The scoreboard walks you through signing up, a
short story and your first flag, and shows your next challenge after that. Its menu leads to:

- **Files**: Mila's notes and start kit, this README, and the source code of the platform;
- **Faulty code**: the lines behind each finding you solved, marked in that source;
- **Lab guide**: every address, the tools and the lab clock.

Your instance has its own flags and secrets, in `.env`; later runs keep them and your progress. After
updating to a newer version, press **Reset lab** once (or run `make reset`): seed data that the new
version adds only arrives with a reset.

| Command | What it does |
|---|---|
| `make up` | Start the CTF (keeps your progress) |
| `make down` | Stop it, keep state |
| `make reset` | Wipe all state and start fresh from the seed |
| `make kali` | Open a Kali box inside the lab, or bring the lab to your own Kali (see [Playing from Kali](#playing-from-kali)) |
| `make logs` | Follow the logs |
| `make test` | Instructors: fresh stack, every control test, solve script and writeup, then a fresh lab again (about seven minutes; wipes progress) |
| `make writeups` | Rebuild the writeup site after editing `writeups/docs/` |
| `make writeups-open` | Open the writeup site on a lab that keeps it closed, after a class |
| `make join TEAM=<file>` | Play this lab as a team of a class, with the team file from the instructor (resets the lab; see [INSTRUCTORS.md](INSTRUCTORS.md#classrooms)) |
| `make classroom TEAMS=<n>` | Instructors: make a class, then `make classroom-up` (`TEAMS=open` for an open scoreboard; see [INSTRUCTORS.md](INSTRUCTORS.md)) |
| `make host TEAMS=<n> ADDRESS=<server>` | Instructors: a whole course on one server, over a VPN (see [INSTRUCTORS.md](INSTRUCTORS.md#hosting-a-course)) |
| `make student-kit` | Instructors: the kit for the team that plays on this lab from its own laptops (see [INSTRUCTORS.md](INSTRUCTORS.md#hosting-a-course)) |

The **Lab** strip at the bottom of Pipelyn shows the lab clock and who you are signed in as.
**Reset lab** puts the platform data back to its starting state without restarting anything.

<!-- github -->
## Screenshots

<table>
<tr>
<td width="50%" valign="top"><img src=".github/screenshots/story.png" width="380" alt="The story, screen 3 of 6: how Pipelyn works"><br><b>The story.</b> Six short screens before the challenges open: who asks for the test, the old report, and how Pipelyn works.</td>
<td width="50%" valign="top"><img src=".github/screenshots/challenges.png" width="380" alt="The challenge board after the first flag"><br><b>The board.</b> Challenges open in order, and a locked one says which challenge opens it.</td>
</tr>
<tr>
<td valign="top"><img src=".github/screenshots/challenge.png" width="380" alt="The challenge Key with a Memory, with its hints"><br><b>A challenge.</b> The line of the old report it tests, three hints that cost points, and the walkthrough.</td>
<td valign="top"><img src=".github/screenshots/pipelyn.png" width="380" alt="Pipelyn, signed in as Mila: the pipeline campaign-weekly"><br><b>Pipelyn,</b> signed in as Mila: a pipeline in her Marketing workspace, with the Lab strip at the bottom.</td>
</tr>
<tr>
<td valign="top"><img src=".github/screenshots/files.png" width="380" alt="Files: the source of the API with line numbers"><br><b>Files.</b> The start kit and the source code of the platform, with line numbers, in the browser.</td>
<td valign="top"><img src=".github/screenshots/facilitator.png" width="380" alt="The Facilitator page: every player's progress"><br><b>Facilitator,</b> for the instructor: every player's progress, and who is stuck.</td>
</tr>
</table>

<details>
<summary>Spoilers: the walkthrough and the writeup of Key with a Memory</summary>
<br>
<table>
<tr>
<td width="50%" valign="top"><img src=".github/screenshots/walkthrough.png" width="380" alt="The walkthrough of Key with a Memory, step 1"><br><b>A walkthrough</b> plays a challenge one step at a time; the challenge then counts for 0 points.</td>
<td width="50%" valign="top"><img src=".github/screenshots/writeup.png" width="380" alt="The writeup of Key with a Memory: the hints and the finding card"><br><b>A writeup</b> starts with the hints and then reads like a finding in a pentest report.</td>
</tr>
</table>
</details>
<!-- /github -->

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

Player tools run as containers next to the lab. There is nothing to install: open a terminal in the
lab's folder, the one you ran `make up` in, and use `docker compose run --rm <tool>`:

```sh
docker compose run --rm scanner image --help
docker compose run --rm agentctl --help
```

In any other folder Docker Compose answers `no configuration file provided`. The tools sit on their
own network and reach the lab the way you do, through the published ports. Inside that network the
registry is `registry:5000` and the relay is `proxy:8443`.

| Tool | What it is |
|---|---|
| `scanner` | `pipescan`, the image scanner the CI runs, with the CI's scanner account. Put the image's name last: `image registry:5000/<name>:<tag>`. |
| `agentctl` | The agent's command line: enroll with an enrollment token, then make signed requests to the relay. It keeps the agent's key in the `agentctl` volume. |

On a lab hosted for a course, players don't need Docker: their team's kit has the same tools as
`./scanner` and `./agentctl`, with the same arguments. The lab guide's
[Running the tools](http://pipelyn.localhost:8080/docs/lab#tools) shows both ways.

## Playing from Kali

Every challenge can be solved from Kali. Which way fits depends on where your Kali is:

| Your Kali | What to do |
|---|---|
| You have none | `make kali` opens a Kali box inside the lab |
| A VM next to the lab | `make kali SSH=kali@192.168.56.101`, on the lab's machine and with your Kali's address |
| The lab runs on it | Nothing: `make up` works on Kali (`sudo apt install docker.io docker-compose`) |
| The lab is hosted for a course | Connect to the VPN and use your team's kit |

**The Kali box** is a shell in a container. It starts in a folder with Mila's start kit and the source,
and has `curl`, `jq`, `nmap`, `ffuf`, `skopeo`, `sftp`, `scanner` and `agentctl`. Addresses and commands
are the same as on your own machine, so you can paste every step of a walkthrough, `docker compose run`
included. Use your own browser next to it. Good to know:

- The first time downloads about 120 MB; the box takes about 450 MB of disk.
- It has no internet while it runs, like the rest of the lab. To add a tool, name it in
  `services/kali/Dockerfile` and run `make kali` again.
- Nothing in the lab can connect back to it. For that there is the request catcher.
- Your files in it stay when you leave. `make reset` wipes them, with the rest of the lab.

**Your own Kali** gets the lab over SSH. On your Kali, first run `sudo systemctl start ssh`. Then
`make kali SSH=...` puts the lab on your Kali's own localhost, with the same addresses as everywhere, and
a kit in `~/pipelyn-kit` with the start kit, the source, `./scanner` and `./agentctl`. The lab itself keeps
listening on its own machine only. Keep the command running while you play.

**Burp and ZAP** listen on port 8080, like Pipelyn. Give their proxy another port. Firefox does not send
`localhost` names through a proxy by itself: set `network.proxy.allow_hijacking_localhost` to `true` in
`about:config`.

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
- labs you host for a course on one server (`make host`), which players reach over OpenVPN;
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
  cannot start ("doesn't map UID 1001", or "are all the IDs mapped in the user namespace?").
  `make up` and `make classroom-up` notice, create that container again on its own, and carry on
  (`scripts/compose-up.sh`).

## License

[MIT](LICENSE): use it, teach with it and change it, as long as the license text stays with it. It
comes without any warranty, and it is vulnerable on purpose: the top of this page says where to run it.

The images are built on other projects, which keep their own licenses. The scoreboard is
[CTFd](https://github.com/CTFd/CTFd) (Apache License 2.0); the sign-in, sign-up and page templates in
`ctfd/plugin/templates/` replace its own and take their forms from it.
