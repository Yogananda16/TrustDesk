-- Runs once, the first time the database volume is created.
-- Turns on pgvector so Postgres can store and search embeddings. No tables yet.
CREATE EXTENSION IF NOT EXISTS vector;
