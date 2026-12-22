#!/bin/sh
# Bring the database up to date, sync the Pipelyn challenges, then start CTFd
# the way the stock image does.
set -eu
cd /opt/CTFd
flask db upgrade
PYTHONPATH=/opt/CTFd python /opt/pipelyn-ctfd/import.py
exec /opt/CTFd/docker-entrypoint.sh
