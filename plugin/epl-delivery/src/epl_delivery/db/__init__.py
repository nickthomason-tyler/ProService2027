"""Database access for the plugin's servers (R1): the environment registry, connections and the read path.

Only server processes import this package. It reads an environment's gitignored `.env` for the SQL
user and never hands credentials to the session (docs/ARCHITECTURE.md, Credentials).
"""
