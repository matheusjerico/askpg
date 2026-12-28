CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS chunks (
    id          text PRIMARY KEY,          -- routine-vacuuming#autovacuum/0
    section     text NOT NULL,             -- routine-vacuuming#autovacuum
    heading     text NOT NULL,
    body        text NOT NULL,
    embedded_by text NOT NULL,             -- which model made the vector
    embedding   vector(768) NOT NULL,
    fts tsvector GENERATED ALWAYS AS (
        setweight(to_tsvector('english', heading), 'A') ||
        setweight(to_tsvector('english', body), 'B')) STORED
);
CREATE INDEX IF NOT EXISTS chunks_fts ON chunks USING gin (fts);
CREATE INDEX IF NOT EXISTS chunks_section ON chunks (section);

-- Questions the manual could not answer. Written by one MCP tool, with its own scope.
CREATE TABLE IF NOT EXISTS gaps (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    asked_at timestamptz NOT NULL DEFAULT now(),
    client_id text NOT NULL,
    question text NOT NULL
);

-- An inverted index you can read: which chunks hold a word, how often, and in how many chunks it appears.
CREATE MATERIALIZED VIEW IF NOT EXISTS postings AS
    SELECT lexeme, id, cardinality(positions) AS times, length(fts) AS chunk_words,
           count(*) OVER (PARTITION BY lexeme) AS chunks_with_word
    FROM chunks, unnest(fts);
CREATE INDEX IF NOT EXISTS postings_lexeme ON postings (lexeme);
