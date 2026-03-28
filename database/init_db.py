"""Initialize the Karim SQLite database from schema.sql."""

import asyncio
import os
import aiosqlite

DB_PATH = os.path.join(os.path.dirname(__file__), "karim.db")
SCHEMA_PATH = os.path.join(os.path.dirname(__file__), "schema.sql")


async def init_database(db_path: str = DB_PATH) -> None:
    with open(SCHEMA_PATH, "r") as f:
        schema_sql = f.read()

    async with aiosqlite.connect(db_path) as db:
        await db.executescript(schema_sql)
        await db.commit()

        cursor = await db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
        tables = await cursor.fetchall()
        table_names = [t[0] for t in tables]
        print(f"Database initialized: {len(table_names)} tables created")
        print(f"Tables: {', '.join(sorted(table_names))}")


if __name__ == "__main__":
    asyncio.run(init_database())
