"""Delta connector (lab stub): a table is a CSV file under the connection's root."""
import os
from datetime import datetime, timezone

from engine.errors import ConnectorError
from engine.tabular import Table, from_csv, listing


def resolve(root: str, locator: str) -> str:
    root = os.path.realpath(root)
    path = os.path.realpath(os.path.join(root, locator.lstrip("/")))
    if os.path.commonpath([root, path]) != root:
        raise ConnectorError(f"locator {locator!r} escapes the table root")
    return path


def read(config: dict, secret: str | None, locator: str, limit: int = 0) -> Table:
    path = resolve(config.get("root", "/lake"), locator)
    if os.path.isdir(path):
        entries = []
        for name in os.listdir(path):
            full = os.path.join(path, name)
            st = os.stat(full)
            entries.append((name.removesuffix(".csv"), "directory" if os.path.isdir(full) else "table", st.st_size,
                            datetime.fromtimestamp(st.st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")))
        return listing(path, entries)
    for candidate in (path + ".csv", path):
        if os.path.isfile(candidate):
            with open(candidate, "rb") as f:
                return from_csv(candidate, f.read())
    raise ConnectorError(f"no such table: {locator}")
