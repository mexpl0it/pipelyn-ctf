"""Process entry point.

The API serves two listeners from one process: the public listener behind the
proxy, and the internal listener that only control-plane components (scheduler,
support tooling) can reach: it binds INTERNAL_HOST, the API's address on the
control network. Set INTERNAL_PORT=0 to run without the internal listener.
"""
import asyncio
import os

import uvicorn

from app.main import app, bootstrap


def _server(port: int, host: str = "0.0.0.0") -> uvicorn.Server:
    return uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_level="info", proxy_headers=False))


async def main() -> None:
    bootstrap()
    public_port = int(os.environ.get("PUBLIC_PORT", "8000"))
    internal_port = int(os.environ.get("INTERNAL_PORT", "8081"))
    servers = [_server(public_port)]
    if internal_port > 0:
        servers.append(_server(internal_port, os.environ.get("INTERNAL_HOST", "0.0.0.0")))
    await asyncio.gather(*(s.serve() for s in servers))


if __name__ == "__main__":
    asyncio.run(main())
