# Running Pipelyn CTF for a group

This guide is for whoever runs a session: a teacher, a trainer, or the host of a meetup. Players
need only the [README](README.md) and, once it runs, the scoreboard's start page.

## How it fits together

- **The scoreboard is the hub.** Players get one address: the scoreboard. Its start page walks
  them through signing up (a unique name and a password; no email address, as nothing is
  mailed), joining their team, opening the lab as Mila and their first flag.
  After that it shows their next challenge. The menu leads to the challenges, the scoreboard, the
  lab guide, and the lab's files: Mila's notes and the source code. Hints and walkthroughs open
  there too.
- **A story comes first.** Before the challenges open, every player walks through six short screens:
  the customer's request, an old pentest report that proves nothing, how Pipelyn works, Mila's
  account, how to play and the goal. It is a good start for a class discussion: what is wrong with
  that report? Every finding then tests one of its lines, and the start page shows which lines a player
  proved wrong. `story_first: false` in `ctfd/challenges.yml` skips it for a group that knows it.
- **Every player or team has a lab of its own**: its own flags, its own Mila and its own request
  catcher, so nobody sees anyone else's work. One machine runs one lab.
- **You are the facilitator.** Sign in to the scoreboard as `admin` and open **Facilitator** in
  the menu (`/admin/pipelyn`). It shows:
  - each player's or team's progress: score, solves, the challenge they work on, how long since
    their last solve, and who is stuck;
  - the challenges with their solves, hints and walkthroughs, each with a link to its walkthrough;
  - flags handed on between teams;
  - how to handle the usual requests during a session, and this guide.

## Pick your setup

| Setup | Players play on | Players need | You need | Players can read their own flags |
|---|---|---|---|---|
| [Self-study](#self-study) | their own machine | Docker and the repo | nothing | yes |
| [Classroom](#classrooms) | their own machines, one lab per team | Docker, the repo and their team's file | one machine on the classroom network for the scoreboard | yes; flags handed between teams are refused |
| [Hosted course](#hosting-a-course) | labs you host, one per team, over a VPN | a browser, OpenVPN, Python 3 and their team's kit | one Linux server with Docker | no |
| [Open scoreboard](#an-open-scoreboard) | their own machines | Docker and the repo | one server with HTTPS for the scoreboard | yes; it is an honour system |

Where players run the lab themselves they can read their own flags from it: the team file,
`.env`, the containers. The scoreboard stops flags handed on between teams, but it is no exam.
CTFd's solve times show a team that submits everything at once. Only in a hosted course do
students have to earn every flag.

The admin password of a scoreboard is `CTFD_ADMIN_PASSWORD`: in `.env` for a lab's own
scoreboard, in `classroom/scoreboard.env` for a class's.

## Self-study

Nothing to set up: each player follows the [README](README.md) (`make up`, then the scoreboard
at <http://pipelyn.localhost:8000>). For a group that plays this way, agree on a time to compare
notes; the writeups make good discussion material afterwards.

## Classrooms

A class plays on one scoreboard, and every team keeps its own lab on its own machine.

**Before the session**

1. On the machine that will run the scoreboard, with its address on the classroom network
   (`192.168.1.10` here):

   ```sh
   make classroom TEAMS=12 CLASS_BIND=192.168.1.10
   make classroom-up
   ```

   This makes `classroom/` (git-ignored, only you can read it). It holds `team-01.env` to
   `team-12.env`, each with that team's own flags, name and password, and `scoreboard.env` for
   you. The scoreboard is CTFd in teams mode with the twelve teams, at `http://192.168.1.10:8100`.
   It listens there and on nothing else; it never listens on every address (`0.0.0.0`).
   - `CLASS_PORT` moves it.
   - `CLASS_URL` sets the address the team files name, when the scoreboard has a name of its own.
2. Open the scoreboard, sign in as `admin` and open **Facilitator**: the twelve teams are there,
   with no members yet.
3. Ask every team to install Docker and clone the repo, and to run `make up` once at home. The
   first build downloads images; after that the lab needs no internet. Teams that want the Kali box
   run `make kali` once at home too.

**On the day**, give each team two things: the scoreboard's address and its team file. Each team
then:

1. runs `make join TEAM=team-03.env` in its lab's folder. It puts the team's flags into `.env`
   and resets the lab. `make join` refuses a file that sets anything else, so a team file cannot
   move a lab, open it to a network or change its secrets;
2. opens the scoreboard. The start page tells them the rest: sign up, join their team with the
   name and password from the file, open the lab as Mila, solve Welcome.

**To try it on one machine first:** `make classroom TEAMS=2`, `make classroom-up`, then
`make join TEAM=classroom/team-01.env`. The scoreboard is at `http://scoreboard.localhost:8100`.

**Afterwards**

- `make classroom-down` stops the scoreboard and keeps its state.
- To start a new class, wipe the scoreboard's state with `sh scripts/classroom.sh compose down -v`,
  then delete `classroom/`.

Players can also share one lab, with `BIND_ADDR` set on a closed classroom network. They then
share Mila's account and the flags, and the request catcher shows every player's exfiltrated
data, flags included, to everyone.

The writeups explain why every attack works, how to detect it and the fix. A lab that plays for a class
keeps its writeup site closed. Have each team run `make writeups-open` in the lab's folder to open it.

## Hosting a course

Your players install only OpenVPN (Kali has it): you host a lab per team and the scoreboard, all on
one server.

**You need** a Linux server with Docker and Compose v2.24 or newer, that players can reach. Count 1 GB of
memory plus 400 MB per team: 8 GB for 12 teams. Your user must be allowed to use Docker.

**1. Start it**, with the server's own name or public address:

```sh
git clone https://github.com/mexpl0it/pipelyn-ctf && cd pipelyn-ctf
make host TEAMS=12 ADDRESS=ctf.example.org
```

This makes `course/` (git-ignored, only you can read it), starts the scoreboard and twelve labs, and
sets up the VPN. Then **open UDP port 1194** in the server's firewall (and in your provider's), and
nothing else. `VPN_PORT` picks another port.

**2. Give every team its kit**: `course/kits/pipelyn-kit-team-03.tar.gz` is team 3's. It holds the team's VPN
file, the team's name and password, and Mila's start kit.

**3. Players join** by following the kit's README:

1. connect: `sudo openvpn pipelyn.ovpn` (one file for the whole team), or OpenVPN Connect on Windows
   and macOS;
2. open the scoreboard at <http://10.66.0.1:8100> and sign up with a name of their own;
3. join their team with its name and password. The start page shows them the rest.

Someone who joins late needs only their team's kit. Make a few more teams than you expect: teams cannot
be added to a running course.

**You follow along** on the same scoreboard: connect with `course/vpn/facilitator.ovpn` and sign in as
`admin`, with `CTFD_ADMIN_PASSWORD` from `course/class/scoreboard.env`.

| Command | What it does |
|---|---|
| `make host-status` | Which labs are up, and how many players of each team are connected |
| `make host-reset TEAM=3` | A fresh lab for team 3; without `TEAM`, for every team. Points stay |
| `make host-writeups` | Open the writeups in every lab, after the course |
| `make host-down` | Stop everything; points stay |
| `make host` | Start the same course again, also after the server restarted |

For a course of several days, a fresh lab every night: `0 4 * * * cd ~/pipelyn-ctf && make host-reset`
in your crontab. For a **new course**, run `sh scripts/host.sh wipe` (it deletes the points), then delete `course/`.

**What keeps it safe.** The labs are deliberately vulnerable, so they publish no ports: the VPN is the
only way in, and only with a file from a kit. The gateway picks the lab by that file: every team finds
its own lab at `10.66.0.1`, and cannot reach another team's lab or players. The labs cannot reach the
internet or each other. Players never get the flags or a shell on the server. What remains: all labs share one
server, so a player who breaks out of a container reaches the others. Use a server that has nothing
else on it, or give every team a VM of its own.

`make test-host-course` plays a course of two teams this way: it connects with the kits, plays every
writeup and tries to get into the other team's lab. The course's networks are `10.66.0.0/16` and
`10.67.0.0/16`: the server's own network must not use those.

### A VM per team

For stricter separation, every team's lab can run on a VM of its own, behind a VPN you set up yourself.

`make up` refuses to listen on every address or on a public one. It accepts:

- loopback;
- the private ranges `10.0.0.0/8`, `172.16.0.0/12` and `192.168.0.0/16`;
- `100.64.0.0/10` (Tailscale's);
- for IPv6, `::1` or `fc00::/7`.

| Machine | Runs | Reached by |
|---|---|---|
| One VM per team: 2 GB memory, 2 vCPUs, 20 GB disk | One lab (about 250 MB of memory at rest) | That team's students, over the VPN |
| One small VM | The class scoreboard | Every student, over the VPN |
| A VPN server (WireGuard, or Tailscale or Headscale) | | Your students and the VMs |

Every lab has the same name, here `pipelyn.lab`, and each team points that name at its own VM.
Then the scoreboard's challenges, the walkthrough links and the writeups name the right lab for
every team.

**Before the course**

1. **The VPN first.** Give every VM and every student an address on it.
   - A team's students reach their own team's VM (ports 8080, 8443, 5000, 2222, 9000 and 8001)
     and the scoreboard (8100), nothing else.
   - Close everything on the VMs' public addresses except SSH for you.
2. **The scoreboard VM** (VPN address `10.8.0.1` here): clone this repo, then run the commands
   below. Keep `classroom/` there.

   ```sh
   make classroom TEAMS=12 CLASS_BIND=10.8.0.1 CLASS_LAB_HOST=pipelyn.lab
   make classroom-up
   ```

3. **Each team's VM** (team 3 at `10.8.3.1`):
   - clone this repo, run `make env`, and set `BIND_ADDR=10.8.3.1` and `LAB_HOST=pipelyn.lab` in
     `.env`;
   - copy `classroom/team-03.env` to the VM, then run `make join TEAM=team-03.env` and
     `make student-kit`.

   The first build downloads images; after that the lab needs no internet.
4. **Make the kits ready**: `student-kit/pipelyn-kit-team-03.tar.gz` is team 3's. It holds:
   - Mila's start kit and the source of `api`, `engine` and `agent`;
   - `./scanner` and `./agentctl`, for the challenges that need the lab's tools;
   - a README with the lab's addresses, the hosts line that points `pipelyn.lab` at `10.8.3.1`,
     and the team's name and password for the scoreboard.

   Students run the walkthroughs' commands from the kit's folder, with `./scanner` and `./agentctl`
   in place of `docker compose run --rm scanner` and `agentctl`.

**On the day**, give each team its kit and the scoreboard's address. The start page takes them
from there: sign up, join the team, set up the kit, open the lab as Mila.

**For a course of several days**, reset every lab each night: the scoreboard keeps the points,
and the lab starts fresh. Add this cron line on each team's VM:

```
0 4 * * * cd ~/pipelyn-ctf && make reset >/dev/null 2>&1
```

With rootless Podman, put the `DOCKER_HOST` your shell uses at the top of the crontab: cron does
not set it.

The writeup site stays closed on a hosted lab. After the course, run `make writeups-open` on each
team's VM to open it.

Students never get the team file or a shell on the VM, so they cannot read their flags: they
have to earn them. `make test` plays every writeup from a stand-in laptop with only a kit
(`tests/hosted/`).

## An open scoreboard

This is for players you do not know beforehand, such as a meetup or anyone online. They make
their own teams on one shared scoreboard, and each plays on a lab on their own machine.

**Before the session**

```sh
make classroom TEAMS=open CLASS_URL=https://scoreboard.example.org
make classroom-up
```

This makes `classroom/scoreboard.env`, with the secret every team's flags are worked out from.
There are no team files. To put it online, run it on a server with HTTPS in front. With Caddy,
for example, the Caddyfile is:

```
scoreboard.example.org { reverse_proxy 127.0.0.1:8100 }
```

Only the scoreboard goes online: it is plain CTFd, and the labs stay on the players' machines.
Behind a second proxy, CTFd sees every player at that proxy's address. Its limit of 10 sign-ups
or logins per 5 seconds is then shared by all players.

**On the day**, players need only the scoreboard's address. The start page walks them through
the rest:

1. sign up, and make a team or join one with the password its maker gives them;
2. download their team's file (`/pipelyn/team-file`), and run `make join` with it in their lab;
3. open the lab as Mila.

The players download their own flags, so the board is an honour system: it shows how far
everyone got, but it cannot stop a player who submits the flags straight from the file.

## During a session

The facilitator page lists the usual requests with the place to handle each:

- a forgotten password (nothing is mailed in the lab, so you set a new one);
- a player in the wrong team;
- a message to everyone;
- an end time;
- a broken lab;
- a stuck team.

**Hints** are the main lever when someone is stuck. Every challenge has three, paid from the
player's score, and CTFd only unlocks what a player can pay. The walkthrough comes last:

| | Gives | Costs |
|---|---|---|
| Hint 1 | where to look: a page, file or route | 10% of the challenge's points |
| Hint 2 | what is wrong there | 25% |
| Hint 3 | the move that exploits it | 50% |
| Walkthrough | every step: why, the command, an example answer, what it tells you | nothing to open, but the challenge then counts for 0 points |

A walkthrough opens with any score, so nobody stays stuck, and the next challenges still open. The
scoreboard counts the walkthroughs each player or team opened before solving; after their own
solve it costs nothing. To give a hint away, award its cost first: open the player or team in the
admin and add an award.

**A walkthrough opened by mistake**, or for a team you want to help: the Facilitator page lists every
opened walkthrough with **Undo**. The challenge then counts in full again.

**To demonstrate a challenge**, open its walkthrough from the Facilitator page and play it on the
big screen, one step at a time. Opening it as admin costs nobody points.

For a session where walkthroughs are part of the lesson, set `walkthrough_points: 100` in
`ctfd/challenges.yml` before you start the scoreboard: they are then free. 50 leaves half of the
points.

To change hints, edit `ctfd/challenges.yml` and the hint boxes at the top of the writeup page.
Then restart the scoreboard: it syncs the hints on every start. `make test-host` checks that the
two match and that every hint names something concrete.

## Troubleshooting

- The lab or scoreboard does not start: see the Podman notes in the [README](README.md#podman-notes).
- A lab shows somebody else's junk: press **Reset lab** at the bottom of Pipelyn, or run
  `make reset` (on a hosted course: `make host-reset TEAM=3`). A team's flags stay; the scoreboard keeps its points.
- A team lost its team file: `classroom/` on the scoreboard's machine has them all. On an open
  scoreboard, the team downloads it again from the start page.
