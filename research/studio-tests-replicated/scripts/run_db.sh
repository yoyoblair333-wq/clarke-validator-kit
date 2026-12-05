#!/usr/bin/env bash
# CI: docker compose -f tests/db-sqlalchemy/docker-compose.yml run tests  ==  pytest -svv in the test image,
# POSTGRES_URL=postgresql+psycopg2://postgres:postgres@postgrestest:5432/postgres (postgres:12.19-alpine).
# Here: no Docker daemon, so a local PostgreSQL 16 cluster on 127.0.0.1:$PGPORT and the same pytest -svv.
# Usage: run_db.sh LABEL [extra pytest args]
set -uo pipefail
source "$(dirname "$0")/env.sh"
L="$1"; shift
mkdir -p "$DATA/db"
if ! su postgres -c "$PGBIN/pg_ctl -D $PGDATA_DIR status" >/dev/null 2>&1; then
  if [ ! -d "$PGDATA_DIR" ]; then
    mkdir -p "$PGDATA_DIR"; chown postgres "$PGDATA_DIR"
    echo postgres > /tmp/w71/pgpw; chown postgres /tmp/w71/pgpw
    su postgres -c "$PGBIN/initdb -D $PGDATA_DIR -U postgres --pwfile=/tmp/w71/pgpw -A md5" > /dev/null
  fi
  su postgres -c "$PGBIN/pg_ctl -D $PGDATA_DIR -o '-p $PGPORT -k /tmp -c listen_addresses=127.0.0.1' -l $PGDATA_DIR/server.log start -w" > /dev/null
fi
cd "$STUDIO"
POSTGRES_URL="postgresql+psycopg2://postgres:postgres@127.0.0.1:$PGPORT/postgres" PYTHONPATH="$STUDIO" \
  "$VUNIT/bin/pytest" -svv tests/db-sqlalchemy -p no:cacheprovider --junitxml="$DATA/db/$L.xml" "$@" > "$DATA/db/$L.log" 2>&1
echo "exit $?" >> "$DATA/db/$L.log"; tail -3 "$DATA/db/$L.log"
