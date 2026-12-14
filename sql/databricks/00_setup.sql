-- Setup: the schema for every pipeline object and the volume for the uploaded files (D-047).
-- scripts/run_databricks.py runs this before the upload, because files need the volume to exist.

CREATE SCHEMA IF NOT EXISTS workspace.outages;

CREATE VOLUME IF NOT EXISTS workspace.outages.raw;
