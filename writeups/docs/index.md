# Pipelyn CTF writeups

!!! warning "Spoilers"
    Every page solves a challenge from start to flag. Try the challenge first. Each page opens with
    the challenge's hints, one at a time, before anything gives the solution away. Playing? Open the
    challenge's walkthrough in CTFd instead: it plays these steps one at a time. The challenge then
    counts for 0 points, and the scoreboard shows that you read it.

Each challenge is one finding from a pentest of a data platform, written the way you would report it:

| Section | What it says |
|---|---|
| Stuck? | The challenge's hints from CTFd, one at a time, before any spoiler |
| Finding card | Finding number, severity, CWE and OWASP category, with links |
| Summary | What goes wrong, in a few lines |
| Where to look | The code that decides, with file and line numbers |
| Normal behaviour | What the platform does when used as intended: the control |
| Exploit | Every step, as commands you can paste, with what comes back |
| Why it works | The assumption that fails |
| Detect it | How a defender spots the attack in the logs, and what leaves no trace |
| Fix | A diff that closes it |
| In real life | How the finding is classified, and where to read more |

## Running the commands

The commands are meant to be pasted into a shell **in the lab's folder** (where `Makefile` is). They
use `curl`, `jq` and `tar`, and `docker compose` for the player tools. They assume the default
addresses: `pipelyn.localhost` and the standard ports. If you set `LAB_HOST` or `PORT_OFFSET` in
`.env`, change the URLs to match.

Secrets you are given come from your start kit in `player/generated/`; everything else is found on
the way. Each page starts from scratch, except where it says it builds on an earlier one. Flags
differ per instance, so the outputs here show them as `PIPE{name_…}`. Dates, sizes and generated
ids in the outputs come from one test run and will differ a little in yours.

These commands are tested: `make test` runs every page's commands against a fresh lab and checks
that each one ends with its flag.

| # | Challenge | Finding | Category | Points |
|---|---|---|---|---|
| 0 | [Welcome](00-welcome.md) | — | Intro | 50 |
| 1 | [Silent Scanner](01-silent-scanner.md) | F1 | CI/CD | 100 |
| 2 | [Key with a Memory](02-key-with-a-memory.md) | F7 | API auth | 100 |
| 3 | [Behind the basePath](03-behind-the-basepath.md) | F10 | Connectors | 100 |
| 4 | [Wrong Schedule](04-wrong-schedule.md) | F6 | Authorization | 200 |
| 5 | [Redirected](05-redirected.md) | F4 | Connectors | 200 |
| 6 | [Relay Backdoor](06-relay-backdoor.md) | F5 | Infra | 200 |
| 7 | [Six Addresses](07-six-addresses.md) | F9 | SSRF | 200 |
| 8 | [One Registry](08-one-registry.md) | F11 | Supply chain | 200 |
| 9 | [Tailored Spec](09-tailored-spec.md) | F2 | Authorization | 300 |
| 10 | [The Customer's Folder](10-customers-folder.md) | F3 | Agent | 300 |
| 11 | [Ghost in the Pool](11-ghost-in-the-pool.md) | F8 | Agent | 300 |
| F | [Payday](payday.md) | chain | Chain | 500 |
