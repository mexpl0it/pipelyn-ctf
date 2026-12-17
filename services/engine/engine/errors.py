class ConnectorError(Exception):
    """A read that failed for a reason the caller should see (bad locator, auth, missing file)."""
