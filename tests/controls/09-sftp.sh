#!/bin/bash
# HR's SFTP server answers on port 2222 through the proxy: password login for
# hr only, SFTP only, and the payroll exports cannot be changed.
. "$(dirname "$0")/../lib.sh"
HOST=${SFTP_HOST:-proxy} PORT=${SFTP_PORT:-2222}

# SSH clients send their version line first; the proxy forwards once it sees it.
banner=$(timeout 5 bash -c "exec 3<>/dev/tcp/$HOST/$PORT && printf 'SSH-2.0-pipelyn-test\r\n' >&3 && head -c 20 <&3" 2>/dev/null | head -n 1)
[[ "$banner" == SSH-2.0-* ]] && _ok "port 2222 answers with an SSH banner" || _bad "port 2222 answers with an SSH banner" "got '$banner'"

sftp_try() { # PASSWORD ACTION -> prints a result word
	python3 - "$HOST" "$PORT" "$1" "$2" <<'PY'
import sys, paramiko
host, port, password, action = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
try:
    c.connect(host, port, username="hr", password=password, timeout=5, allow_agent=False, look_for_keys=False)
except paramiko.AuthenticationException:
    print("auth-failed"); sys.exit()
if action == "shell":
    try:
        _, out, _ = c.exec_command("id", timeout=5); print("shell:" + out.read().decode().strip())
    except Exception:
        print("no-shell")
    sys.exit()
s = c.open_sftp()
if action == "list":
    print(",".join(sorted(s.listdir("/"))))
elif action == "write-private":
    try:
        s.open("/private/salaries_2025.csv", "w").write("x"); print("written")
    except (PermissionError, OSError):
        print("refused")
PY
}

check_eq "$(sftp_try wrong-password list)" auth-failed "a wrong password is refused"
check_eq "$(sftp_try "$HR_SFTP_PASSWORD" list)" "private,upload" "hr sees only its chroot (private, upload)"
check_eq "$(sftp_try "$HR_SFTP_PASSWORD" write-private)" refused "hr cannot change the payroll exports"
r=$(sftp_try "$HR_SFTP_PASSWORD" shell)
[[ "$r" != *uid=* ]] && _ok "hr gets no shell" || _bad "hr gets no shell" "$r"
summary
