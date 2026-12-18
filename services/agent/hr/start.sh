#!/bin/sh
# agent-hr: the agent on Hoppa's HR server, pool hr-onprem.
# Writes the server's per-instance files, then runs the agent without the
# provisioning variables in its environment.
set -eu

ssh_dir=/srv/customer/.ssh
printf '%s\n' "$FLAG_10" > "$ssh_dir/flag.txt"
python - <<'PY'
import hashlib
import os
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

from agent.relay import Identity, save_identity

# The customer's deploy key for their payroll drop (generated per instance).
ssh = Path("/srv/customer/.ssh")
key = Ed25519PrivateKey.generate()
(ssh / "id_ed25519").write_bytes(key.private_bytes(Encoding.PEM, PrivateFormat.OpenSSH, NoEncryption()))
(ssh / "id_ed25519.pub").write_bytes(key.public_key().public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH) + b" payroll-drop@hoppa\n")
for name in ("id_ed25519", "flag.txt"):
    (ssh / name).chmod(0o600)

# The agent key was provisioned with the enrollment token.
seed = hashlib.sha256(f"pipelyn-agent:{os.environ['AGENT_HR_ENROLL_TOKEN']}".encode()).digest()
save_identity(Path(os.environ["AGENT_STATE"]), Identity.from_seed(seed), {"name": "hr-srv-01", "pool": "hr-onprem"})
PY
exec env -u FLAG_10 -u AGENT_HR_ENROLL_TOKEN python -m agent.run
