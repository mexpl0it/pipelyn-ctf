# 0 Welcome

<!-- flag: FLAG_00 -->

**Points:** 50 · **Category:** Intro

The flag is the onboarding badge code in Mila's notes. Its points pay for a first hint.

## Steps

Mila's notes are generated per instance when the lab first starts:

```bash
cat player/generated/notes-mila.md
```

```text
# Mila's notes
...
## Pipelyn login

- URL: http://pipelyn.localhost:8080
- Email: mila@hoppa.ctf
- Password: 3f9c…
- Workspace: Marketing (Builder)
...
- Onboarding badge code (enter it in the CTF scoreboard): PIPE{welcome_…}
```

Take the badge code alone:

```bash
grep -o 'PIPE{[^}]*}' player/generated/notes-mila.md
```

```text
PIPE{welcome_…}
```

Submit it in CTFd at <http://pipelyn.localhost:8000>.

## What else is in the notes

The notes hold everything the next challenges start from:

- Mila's password: open <http://pipelyn.localhost:8080> and press **Sign in as Mila**, or sign in
  with the password.
- An API key from her time in Finance (Key with a Memory).
- The relay and the request catcher (Redirected, Relay Backdoor and Six Addresses).

Most pages below sign in as Mila from the command line first. This is how:

```bash
PIPELYN=http://pipelyn.localhost:8080
MILA_PASSWORD=$(sed -n 's/^- Password: //p' player/generated/notes-mila.md)
MILA=$(curl -s "$PIPELYN/api/v1/auth/login" -H 'Content-Type: application/json' \
  -d "{\"email\": \"mila@hoppa.ctf\", \"password\": \"$MILA_PASSWORD\"}" | jq -r .token)
curl -s "$PIPELYN/api/v1/me" -H "Authorization: Bearer $MILA" | jq '{user: .user.email, workspaces: [.workspaces[].slug]}'
```

```text
{
  "user": "mila@hoppa.ctf",
  "workspaces": [
    "marketing"
  ]
}
```

The rest of `player/generated/` is for later: `cell-values.yaml` (Relay Backdoor and
Six Addresses) and `agent-bundle.md` (One Registry).
