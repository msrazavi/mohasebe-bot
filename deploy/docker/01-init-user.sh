#!/bin/sh
set -eu
psql --set ON_ERROR_STOP=1 --username postgres --dbname mohasebe <<'SQL'
\getenv app_password APP_DB_PASSWORD
CREATE ROLE mohasebe LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'app_password';
ALTER DATABASE mohasebe OWNER TO mohasebe;
REVOKE ALL ON DATABASE mohasebe FROM PUBLIC;
SQL
