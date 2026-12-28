import os

import psycopg
from pgvector.psycopg import register_vector

DSN = os.environ.get("ASKPG_DSN", "postgresql://askpg:local-only@localhost:5433/askpg")


def connect() -> psycopg.Connection:
    conn = psycopg.connect(DSN, autocommit=True)
    register_vector(conn)
    return conn
