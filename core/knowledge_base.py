"""SQLite-backed teachable memory with full CRUD, expiry, reference counting.
Section 4.4."""

import os
from datetime import datetime, timedelta
from typing import Optional

import aiosqlite
import structlog

from models.schemas import KnowledgeEntry

log = structlog.get_logger()

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "database", "karim.db")


class KnowledgeBase:
    def __init__(self, db_path: str = None):
        self.db_path = db_path or DB_PATH
        self._next_id = 1

    async def _get_next_id(self) -> str:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT COUNT(*) FROM knowledge")
            row = await cursor.fetchone()
            count = row[0] if row else 0
        return f"kb-{count + 1:04d}"

    async def add(self, entry: KnowledgeEntry) -> str:
        """Add a knowledge entry. Returns the ID."""
        if not entry.id:
            entry.id = await self._get_next_id()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """INSERT OR REPLACE INTO knowledge
                   (id, created_at, category, content, price, price_upper, instrument,
                    level_type, applies_to_layer, rule_type, active, expires_at, priority,
                    times_referenced, last_referenced)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    entry.id, entry.created_at.isoformat(), entry.category, entry.content,
                    entry.price, entry.price_upper, entry.instrument, entry.level_type,
                    entry.applies_to_layer, entry.rule_type, 1 if entry.active else 0,
                    entry.expires_at.isoformat() if entry.expires_at else None,
                    entry.priority, entry.times_referenced,
                    entry.last_referenced.isoformat() if entry.last_referenced else None,
                ),
            )
            await db.commit()
        log.info("kb_entry_added", id=entry.id, category=entry.category)
        return entry.id

    async def get(self, entry_id: str) -> Optional[KnowledgeEntry]:
        """Get a single entry by ID."""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT * FROM knowledge WHERE id = ?", (entry_id,))
            row = await cursor.fetchone()
        return self._row_to_entry(row) if row else None

    async def get_all_active(self) -> list[KnowledgeEntry]:
        """Get all active, non-expired entries."""
        now = datetime.utcnow().isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT * FROM knowledge WHERE active = 1 AND (expires_at IS NULL OR expires_at > ?)",
                (now,),
            )
            rows = await cursor.fetchall()
        return [self._row_to_entry(r) for r in rows]

    async def get_by_category(self, category: str) -> list[KnowledgeEntry]:
        """Get all active entries of a specific category."""
        entries = await self.get_all_active()
        return [e for e in entries if e.category == category]

    async def deactivate(self, entry_id: str) -> bool:
        """Deactivate (soft delete) an entry."""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("UPDATE knowledge SET active = 0 WHERE id = ?", (entry_id,))
            await db.commit()
            return cursor.rowcount > 0

    async def reference(self, entry_id: str) -> None:
        """Increment reference count for an entry."""
        now = datetime.utcnow().isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE knowledge SET times_referenced = times_referenced + 1, last_referenced = ? WHERE id = ?",
                (now, entry_id),
            )
            await db.commit()

    def _row_to_entry(self, row) -> KnowledgeEntry:
        return KnowledgeEntry(
            id=row[0],
            created_at=datetime.fromisoformat(row[1]) if row[1] else datetime.utcnow(),
            category=row[2],
            content=row[3],
            price=row[4],
            price_upper=row[5],
            instrument=row[6],
            level_type=row[7],
            applies_to_layer=row[8],
            rule_type=row[9],
            active=bool(row[10]),
            expires_at=datetime.fromisoformat(row[11]) if row[11] else None,
            priority=row[12],
            times_referenced=row[13],
            last_referenced=datetime.fromisoformat(row[14]) if row[14] else None,
        )
