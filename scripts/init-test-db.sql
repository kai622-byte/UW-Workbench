-- Runs once, when the database container is first created.
-- A second database for the test suite, so tests never touch development data.
CREATE DATABASE workbench_test OWNER workbench;
