"""What a read returns: a table, from a CSV file or a directory listing."""
import csv
import io
from dataclasses import dataclass, field


@dataclass
class Table:
    path: str
    columns: list[str]
    rows: list[list[str]] = field(default_factory=list)
    kind: str = "file"

    def preview(self, limit: int) -> dict:
        return {"path": self.path, "kind": self.kind, "columns": self.columns,
                "rows": self.rows[:limit], "total_rows": len(self.rows)}


def from_csv(path: str, data: bytes) -> Table:
    reader = csv.reader(io.StringIO(data.decode("utf-8", errors="replace")))
    lines = [row for row in reader if row]
    if not lines:
        return Table(path, [], [])
    return Table(path, lines[0], lines[1:])


def listing(path: str, entries: list[tuple[str, str, int, str]]) -> Table:
    """entries: (name, type, size, modified)."""
    rows = [[name, kind, str(size), modified] for name, kind, size, modified in sorted(entries)]
    return Table(path, ["name", "type", "size", "modified"], rows, kind="directory")
