#!/bin/bash
# The shared-pg NetworkPolicy reaches a new pod a few seconds after it starts,
# and the migration gives up on the first refused connection without saying why.
# psql prints the reason on every attempt.
for _ in $(seq 1 30); do
  psql --no-psqlrc --quiet --command='SELECT 1' >/dev/null && exit 0
  sleep 2
done
echo "database not reachable" >&2
exit 1
