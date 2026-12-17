"""What each workspace role may do."""

_VIEWER = frozenset({"pipelines.read", "runs.read", "connections.read"})
_BUILDER = _VIEWER | {
    "pipelines.write",
    "runs.write",
    "schedules.write",
    "webhooks.write",
    "canvas.use",
    "audit.read",
    "keys.own",
}
_ADMIN = _BUILDER | {"connections.write", "jobs.write", "pools.manage"}
_OWNER = _ADMIN | {"members.manage"}

ROLE_CAPS: dict[str, frozenset[str]] = {
    "Viewer": _VIEWER,
    "Builder": frozenset(_BUILDER),
    "Admin": frozenset(_ADMIN),
    "Owner": frozenset(_OWNER),
}
