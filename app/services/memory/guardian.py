import hashlib
import json
from fastapi import HTTPException
from app.services.firewall.dlp import detect_sensitive
from app.services.firewall.regex_engine import regex_engine
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.memory_object import MemoryObject


class MemoryGuardianService:
    def _calculate_hash(
        self, agent_id, fact, timestamp, layer="", source="", source_type="", parent_hash=None
    ):
        from datetime import timezone

        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        payload = [
            str(agent_id),
            fact,
            timestamp.astimezone(timezone.utc).isoformat(),
            layer,
            source,
            source_type,
            parent_hash,
        ]
        return hashlib.sha256(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
        ).hexdigest()

    async def get_latest_memory(self, db: AsyncSession, agent_id: uuid.UUID) -> Optional[MemoryObject]:
        result = await db.execute(
            select(MemoryObject)
            .where(MemoryObject.agent_id == agent_id, MemoryObject.is_active.is_(True))
            .order_by(MemoryObject.created_at.desc())
            .limit(1)
        )
        return result.scalars().first()

    def verify_memory(self, memory: MemoryObject) -> bool:
        """
        Verifies the cryptographic hash of a stored memory object.
        Returns True if valid, False if tampered.
        """
        expected_hash = self._calculate_hash(
            memory.agent_id,
            memory.fact,
            memory.created_at,
            memory.layer,
            memory.source,
            memory.source_type,
            memory.parent_hash,
        )
        return memory.hash == expected_hash

    def verify_chain(self, memories: list[MemoryObject]) -> list[MemoryObject]:
        """Verify individual hashes and parent_hash chain continuity across active memories.

        Note: Unkeyed SHA-256 checksums detect accidental corruption, partial deletion,
        forks, and reordering, but cannot authenticate against a privileged DB writer.
        """
        if not memories:
            return []
        invalid: dict[uuid.UUID, MemoryObject] = {}
        by_parent: dict[str | None, list[MemoryObject]] = {}
        valid_hashes: set[str] = set()
        for mem in memories:
            if not self.verify_memory(mem):
                invalid[mem.id] = mem
            elif mem.hash:
                if mem.hash in valid_hashes:
                    invalid[mem.id] = mem
                valid_hashes.add(mem.hash)
            by_parent.setdefault(mem.parent_hash, []).append(mem)

        roots = by_parent.get(None, [])
        if len(roots) != 1:
            for mem in roots:
                invalid[mem.id] = mem

        visited: set[uuid.UUID] = set()
        if len(roots) == 1 and roots[0].id not in invalid:
            current = roots[0]
            visited.add(current.id)
            while True:
                children = by_parent.get(current.hash, [])
                if len(children) != 1:
                    for child in children:
                        invalid[child.id] = child
                    break
                nxt = children[0]
                if nxt.id in visited:
                    invalid[nxt.id] = nxt
                    break
                cur_ts = (
                    current.created_at.replace(tzinfo=timezone.utc)
                    if current.created_at.tzinfo is None
                    else current.created_at.astimezone(timezone.utc)
                )
                nxt_ts = (
                    nxt.created_at.replace(tzinfo=timezone.utc)
                    if nxt.created_at.tzinfo is None
                    else nxt.created_at.astimezone(timezone.utc)
                )
                if nxt_ts < cur_ts:
                    invalid[nxt.id] = nxt
                visited.add(nxt.id)
                current = nxt

        for mem in memories:
            if mem.id not in visited:
                invalid[mem.id] = mem
        return list(invalid.values())

    async def write_memory(
        self, db: AsyncSession, agent_id: uuid.UUID, layer: str, fact: str, source: str, source_type: str
    ) -> MemoryObject:
        text = " ".join((fact, source, source_type))
        if detect_sensitive(text) or regex_engine.evaluate(text)["max_severity"] >= 80:
            raise HTTPException(422, "Sensitive or known injection content rejected from memory")
        active_memories = (
            await db.scalars(
                select(MemoryObject)
                .where(MemoryObject.agent_id == agent_id, MemoryObject.is_active.is_(True))
                .order_by(MemoryObject.created_at.asc(), MemoryObject.id.asc())
            )
        ).all()
        if self.verify_chain(active_memories):
            raise HTTPException(409, "Latest memory integrity check failed")
        latest_memory = active_memories[-1] if active_memories else None
        parent_hash = latest_memory.hash if latest_memory else None

        # Ensure strictly monotonic UTC timestamps within an agent's active chain.
        now = datetime.now(timezone.utc)
        if latest_memory is not None:
            latest_ts = (
                latest_memory.created_at.replace(tzinfo=timezone.utc)
                if latest_memory.created_at.tzinfo is None
                else latest_memory.created_at.astimezone(timezone.utc)
            )
            if now <= latest_ts:
                now = latest_ts + timedelta(microseconds=1)

        new_hash = self._calculate_hash(agent_id, fact, now, layer, source, source_type, parent_hash)

        validation_status = "validated" if layer == "working" else "pending"

        memory_obj = MemoryObject(
            agent_id=agent_id,
            layer=layer,
            fact=fact,
            source=source,
            source_type=source_type,
            hash=new_hash,
            parent_hash=parent_hash,
            validation_status=validation_status,
            is_active=True,
            created_at=now,
        )
        db.add(memory_obj)
        await db.commit()
        await db.refresh(memory_obj)

        return memory_obj

    async def rollback(self, db: AsyncSession, agent_id: uuid.UUID, to_timestamp: datetime) -> int:
        """
        Rollbacks memory to a specific timestamp by marking newer memories as is_active=False.
        Returns the number of objects rolled back.
        """
        # Fetch active memories after the timestamp
        result = await db.execute(
            select(MemoryObject)
            .where(MemoryObject.agent_id == agent_id)
            .where(MemoryObject.created_at > to_timestamp)
            .where(MemoryObject.is_active.is_(True))
        )
        memories_to_rollback = result.scalars().all()

        count = 0
        for memory in memories_to_rollback:
            memory.is_active = False
            count += 1

        # The endpoint commits these changes together with the operator audit row.
        await db.flush()

        return count


memory_guardian = MemoryGuardianService()
