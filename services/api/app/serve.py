"""Process entry point.

The API serves two listeners from one process: the public listener behind the
proxy, and the internal listener that only cell components (scheduler, support
tooling) can reach. Set INTERNAL_PORT=0 to run without the internal listener.
"""
import asyncio
import os

import uvicorn

from app.main import app, bootstrap


def _server(port: int) -> uvicorn.Server:
    return uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=port, log_level="info", proxy_headers=False))


async def main() -> None:
    bootstrap()
    public_port = int(os.environ.get("PUBLIC_PORT", "8000"))
    internal_port = int(os.environ.get("INTERNAL_PORT", "8081"))
    servers = [_server(public_port)]
    if internal_port > 0:
        servers.append(_server(internal_port))
    await asyncio.gather(*(s.serve() for s in servers))


if __name__ == "__main__":
    asyncio.run(main())
