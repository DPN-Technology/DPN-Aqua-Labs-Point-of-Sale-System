-- DPN Aqua Labs POS v2.6 central store database
-- Run this as a PostgreSQL administrator on the store database server.
CREATE ROLE dpn_aqua LOGIN PASSWORD 'CHANGE_THIS_TO_A_LONG_RANDOM_PASSWORD';
CREATE DATABASE dpn_aqua_labs OWNER dpn_aqua ENCODING 'UTF8';
\connect dpn_aqua_labs
REVOKE ALL ON DATABASE dpn_aqua_labs FROM PUBLIC;
GRANT CONNECT, TEMPORARY ON DATABASE dpn_aqua_labs TO dpn_aqua;
ALTER SCHEMA public OWNER TO dpn_aqua;
GRANT ALL ON SCHEMA public TO dpn_aqua;
