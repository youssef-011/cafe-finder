-- Run as the schema owner after upgrade, before admitting traffic.
BEGIN;
GRANT SELECT, INSERT ON users TO cafe_runtime;
GRANT SELECT ON cafes TO cafe_runtime;
GRANT SELECT, INSERT, DELETE ON favorites TO cafe_runtime;
GRANT SELECT, INSERT, UPDATE, DELETE ON reviews, refresh_sessions TO cafe_runtime;
COMMIT;
