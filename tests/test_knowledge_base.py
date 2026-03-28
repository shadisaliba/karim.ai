"""Tests for Knowledge Base."""

import os
import pytest
import pytest_asyncio
import aiosqlite
from datetime import datetime, timedelta

from core.knowledge_base import KnowledgeBase
from models.schemas import KnowledgeEntry

TEST_DB = os.path.join(os.path.dirname(os.path.dirname(__file__)), "database", "test_kb.db")


@pytest_asyncio.fixture
async def kb():
    schema_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "database", "schema.sql")
    if os.path.exists(TEST_DB):
        os.remove(TEST_DB)
    async with aiosqlite.connect(TEST_DB) as db:
        with open(schema_path) as f:
            await db.executescript(f.read())
        await db.commit()
    k = KnowledgeBase(db_path=TEST_DB)
    yield k
    if os.path.exists(TEST_DB):
        os.remove(TEST_DB)


class TestKnowledgeBase:
    async def test_add_and_get(self, kb):
        entry = KnowledgeEntry(id="kb-0001", category="level", content="major support",
                               price=85000, priority=5)
        await kb.add(entry)
        result = await kb.get("kb-0001")
        assert result is not None
        assert result.price == 85000
        assert result.priority == 5

    async def test_get_all_active(self, kb):
        await kb.add(KnowledgeEntry(id="kb-0001", category="level", content="test1"))
        await kb.add(KnowledgeEntry(id="kb-0002", category="bias", content="test2"))
        entries = await kb.get_all_active()
        assert len(entries) == 2

    async def test_deactivate(self, kb):
        await kb.add(KnowledgeEntry(id="kb-0001", category="level", content="test"))
        ok = await kb.deactivate("kb-0001")
        assert ok is True
        entries = await kb.get_all_active()
        assert len(entries) == 0

    async def test_get_by_category(self, kb):
        await kb.add(KnowledgeEntry(id="kb-0001", category="level", content="test1"))
        await kb.add(KnowledgeEntry(id="kb-0002", category="bias", content="test2"))
        await kb.add(KnowledgeEntry(id="kb-0003", category="level", content="test3"))
        levels = await kb.get_by_category("level")
        assert len(levels) == 2

    async def test_reference_counting(self, kb):
        await kb.add(KnowledgeEntry(id="kb-0001", category="level", content="test"))
        await kb.reference("kb-0001")
        await kb.reference("kb-0001")
        entry = await kb.get("kb-0001")
        assert entry.times_referenced == 2

    async def test_expired_entries_filtered(self, kb):
        expired = KnowledgeEntry(id="kb-0001", category="level", content="expired",
                                 expires_at=datetime.utcnow() - timedelta(hours=1))
        await kb.add(expired)
        entries = await kb.get_all_active()
        assert len(entries) == 0
