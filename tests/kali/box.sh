#!/bin/bash
# Runs in the Kali box (tests/kali/run.sh): the tools, what the box can reach, and every writeup.
. /tests/lib.sh
PAGES=/writeups
lab=http://$LAB_HOST:$PORT_WEB
work=$(mktemp -d)
yes() { if eval "$2" >"$work/out" 2>&1; then _ok "$1"; else _bad "$1" "$(tail -n 3 "$work/out")"; fi; }

yes "it is Kali, and you are not root" 'grep -q "^ID=kali" /etc/os-release && [ "$(id -u)" != 0 ]'
yes "it starts in a folder with Mila's notes, filled in, and the source" \
	'grep -q "$FLAG_00" player/generated/notes-mila.md && ! grep -q @@ player/generated/notes-mila.md && [ -s services/engine/engine/connectors/sftp.py ]'
yes "without what would spoil the game" '[ ! -e services/agent/hr ] && [ ! -e writeups ] && ! grep -rqF -e "$FLAG_05" -e "$FLAG_FINAL" .'
yes "nmap finds the lab's five ports" \
	'nmap -p $PORT_WEB,$PORT_RELAY,$PORT_REGISTRY,$PORT_SFTP,$PORT_CATCHER $LAB_HOST | tee /dev/stderr | grep -c " open " | grep -qx 5'
printf '#!/bin/sh\necho "$FLAG_09"\n' >"$work/password" && chmod +x "$work/password"
yes "sftp opens the lab's file server" \
	'echo pwd | SSH_ASKPASS=$work/password SSH_ASKPASS_REQUIRE=force sftp -q -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -P $PORT_SFTP hr@$LAB_HOST | grep -q "Remote working directory"'
yes "ffuf finds the API's health page" 'printf "health\nnope\n" >$work/words && ffuf -s -mc 200 -u $lab/api/FUZZ -w $work/words | grep -qx health'
yes "skopeo reads an image in the registry" \
	'skopeo inspect --no-tags --override-os linux --tls-verify=false --creds "scanner:$PIPESCAN_REGISTRY_PASSWORD" docker://$LAB_HOST:$PORT_REGISTRY/cell/api:1.9 | grep -q Digest'
yes "the scoreboard answers too" 'curl -sfL -o /dev/null http://$LAB_HOST:$PORT_CTFD/login'
yes "the box has no way to the internet" '! curl -s -m 4 -o /dev/null http://1.1.1.1 && ! curl -s -m 4 -o /dev/null http://203.0.113.50:9000'
yes "and does not see the lab's inside" '! getent hosts api && ! getent hosts crm && ! getent hosts sftp'

docker volume rm pipelyn_agentctl  # as the walkthrough says: on a lab that was played before
for page in "$PAGES"/[0-9][0-9]-*.md "$PAGES"/payday.md; do
	name=$(basename "$page" .md)
	var=$(python3 /tests/writeups/extract.py flag "$page")
	python3 /tests/writeups/extract.py player "$page" "$LAB_HOST" >"$work/$name.sh"
	# A shell of its own, like a player's: nothing of this test in its environment but the box's settings.
	out=$(env $(env | sed -n 's/^\(FLAG_[0-9A-Z]*\)=.*/-u \1/p') timeout 300 bash "$work/$name.sh" 2>&1)
	if [ -n "$var" ] && [[ "$out" == *"${!var}"* ]]; then
		_ok "$name: its commands, as written, end with its flag"
	else
		_bad "$name: its commands, as written, end with its flag" "$(tail -n 15 <<<"$out")"
	fi
done
summary
