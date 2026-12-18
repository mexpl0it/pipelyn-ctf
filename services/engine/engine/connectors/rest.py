"""REST connector: reads JSON from an HTTP API into rows.

A list becomes one row per item; an object with a list under a known key
(`data`, `items`, `customers`, `invoices`) becomes one row per item of that
list; any other object becomes a single row. Paged APIs are followed through
their `Link: <…>; rel="next"` header.
"""
import json

import httpx

from engine.errors import ConnectorError
from engine.tabular import Table

MAX_BYTES = 1 << 20
MAX_PAGES = 5
LIST_KEYS = ("data", "items", "customers", "invoices")


def request_url(base_url: str, locator: str) -> str:
    # Locators are paths on the API, so a read always starts on the base URL.
    return base_url.rstrip("/") + "/" + locator.lstrip("/")


def auth_headers(config: dict, secret: str | None) -> dict:
    if not secret:
        return {}
    if config.get("auth") == "bearer":
        return {"Authorization": f"Bearer {secret}"}
    if config.get("auth") == "header":
        return {config.get("headerName") or "X-Api-Key": secret}
    return {}


def read(config: dict, secret: str | None, locator: str, limit: int = 20) -> Table:
    url = request_url(config.get("baseUrl", ""), locator)
    records: list = []
    source = url
    # The auth header is a default of the client, so it goes out with every
    # request the client makes: paging and redirects included.
    with httpx.Client(headers=auth_headers(config, secret), follow_redirects=True, max_redirects=5,
                      timeout=10) as client:
        for page in range(MAX_PAGES):
            resp = _get(client, url)
            if page == 0:
                source = str(resp.url)
            records.extend(_records(resp))
            url = resp.links.get("next", {}).get("url")
            if not url or len(records) >= limit:
                break
    return _table(source, records)


def _get(client: httpx.Client, url: str) -> httpx.Response:
    try:
        resp = client.get(url)
    except httpx.TooManyRedirects:
        raise ConnectorError(f"too many redirects from {url}") from None
    except httpx.TimeoutException:
        raise ConnectorError(f"timed out reading {url}") from None
    except (httpx.HTTPError, httpx.InvalidURL):
        raise ConnectorError(f"cannot reach {url}") from None
    if not resp.is_success:
        raise ConnectorError(f"HTTP {resp.status_code} from {resp.url}")
    if len(resp.content) > MAX_BYTES:
        raise ConnectorError(f"response from {resp.url} is larger than 1 MiB")
    return resp


def _records(resp: httpx.Response) -> list:
    ctype = resp.headers.get("content-type", "")
    if "json" not in ctype.split(";")[0]:
        raise ConnectorError(f"expected JSON from {resp.url}, got {ctype or 'no content type'} (HTTP {resp.status_code})")
    try:
        data = resp.json()
    except ValueError:
        raise ConnectorError(f"invalid JSON from {resp.url}") from None
    if isinstance(data, dict):
        lists = [data[k] for k in LIST_KEYS if isinstance(data.get(k), list)]
        data = lists[0] if lists else [data]
    if not isinstance(data, list):
        data = [data]
    return [item if isinstance(item, dict) else {"value": item} for item in data]


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        return json.dumps(value, separators=(",", ":"))
    return str(value)


def _table(path: str, records: list[dict]) -> Table:
    columns: list[str] = []
    for record in records:
        for key in record:
            if key not in columns:
                columns.append(key)
    rows = [[_cell(record.get(c)) for c in columns] for record in records]
    return Table(path, columns, rows)
