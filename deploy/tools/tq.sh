#!/bin/sh
# psql against a named db (default scratch) reading SQL from stdin, read-write only on scratch
DB=${1:-assistant_groomtest}
docker exec -i personal-assistant-design-postgres-1 sh -c "psql -X -q -At -U \$POSTGRES_USER -d $DB"
