"""SFTP connector: reads a file (CSV) or lists a directory under the base path."""
import socket
import stat
from datetime import datetime, timezone

import paramiko

from engine.errors import ConnectorError
from engine.tabular import Table, from_csv, listing

MAX_BYTES = 1 << 20


def remote_path(base_path: str, locator: str) -> str:
    # Locators are relative to the connection's base path; a leading slash is
    # tolerated so "/report.csv" and "report.csv" mean the same file.
    return base_path.rstrip("/") + "/" + locator.lstrip("/")


def read(config: dict, secret: str | None, locator: str, limit: int = 0) -> Table:
    host, port = config.get("host", ""), int(config.get("port", 22))
    path = remote_path(config.get("basePath", "/"), locator)
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        client.connect(host, port, username=config.get("username"), password=secret or "", timeout=5,
                       banner_timeout=5, auth_timeout=5, allow_agent=False, look_for_keys=False)
        sftp = client.open_sftp()
        try:
            st = sftp.stat(path)
        except FileNotFoundError:
            raise ConnectorError(f"no such file or directory: {path}") from None
        if stat.S_ISDIR(st.st_mode):
            entries = [(a.filename, "directory" if stat.S_ISDIR(a.st_mode) else "file", a.st_size or 0,
                        datetime.fromtimestamp(a.st_mtime or 0, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
                       for a in sftp.listdir_attr(path)]
            return listing(path, entries)
        with sftp.open(path, "rb") as f:
            return from_csv(path, f.read(MAX_BYTES))
    except PermissionError:
        raise ConnectorError(f"permission denied: {path}") from None
    except paramiko.AuthenticationException:
        raise ConnectorError(f"authentication failed for {config.get('username')}@{host}") from None
    except (socket.error, paramiko.SSHException) as exc:
        raise ConnectorError(f"cannot reach sftp://{host}:{port}: {exc}") from None
    finally:
        client.close()
