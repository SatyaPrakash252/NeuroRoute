"""NeuroRoute — Async SQLite repository layer."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import aiosqlite

from backend.core.types import BanditState, RouteReceipt
from backend.db.models import SCHEMA_SQL


class Repository:
    """Async SQLite repository for NeuroRoute."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = str(db_path)
        self._conn: aiosqlite.Connection | None = None

    async def init(self) -> None:
        """Open connection and create tables if missing."""
        # Handle sqlite+aiosqlite:///path format if passed from settings
        path = self.db_path
        if path.startswith("sqlite+aiosqlite:///"):
            path = path.replace("sqlite+aiosqlite:///", "", 1)
        elif path.startswith("sqlite:///"):
            path = path.replace("sqlite:///", "", 1)

        self._conn = await aiosqlite.connect(path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.executescript(SCHEMA_SQL)
        # Safe schema migration for pre-existing local SQLite databases
        async with self._conn.execute("PRAGMA table_info(receipts)") as cur:
            cols = {row["name"] for row in await cur.fetchall()}
        if "owner_ns" not in cols:
            await self._conn.execute(
                "ALTER TABLE receipts ADD COLUMN owner_ns TEXT NOT NULL DEFAULT 'global'"
            )
        await self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_receipts_owner_ns ON receipts(owner_ns, created_at DESC)"
        )
        await self._conn.commit()

    async def close(self) -> None:
        """Close the database connection."""
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    def _require_conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Repository not initialized. Call await repo.init() first.")
        return self._conn

    async def save_receipt(self, receipt: RouteReceipt, owner_ns: str = "global") -> None:
        """Persist a RouteReceipt and its node results without silently overwriting another owner's ID."""
        conn = self._require_conn()
        template_id = receipt.plans[-1].template_id if receipt.plans else "unknown"
        abstained = 1 if "abstained" in receipt.flags else 0
        cached = 1 if "cached" in receipt.flags else 0
        conf_final = receipt.confidence.final if receipt.confidence else None

        await conn.execute(
            """
            INSERT INTO receipts (
                request_id, owner_ns, query, answer, template_id, shadow_cost,
                latency_ms, tokens_in, tokens_out, confidence_final,
                abstained, cached, receipt_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                receipt.request_id,
                owner_ns,
                receipt.query,
                receipt.answer,
                template_id,
                receipt.totals.shadow_cost,
                receipt.totals.latency_ms,
                receipt.totals.tokens_in,
                receipt.totals.tokens_out,
                conf_final,
                abstained,
                cached,
                receipt.model_dump_json(),
                receipt.created_at,
            ),
        )

        for nr in receipt.node_results:
            await conn.execute(
                """
                INSERT INTO node_runs (
                    request_id, node_id, node_type, status, provider,
                    model_id, latency_ms, tokens_in, tokens_out,
                    shadow_cost, error, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    receipt.request_id,
                    nr.id,
                    nr.type.value,
                    nr.status.value,
                    nr.provider.value if nr.provider else None,
                    nr.model_id,
                    nr.latency_ms,
                    nr.tokens_in,
                    nr.tokens_out,
                    nr.shadow_cost,
                    nr.error,
                    time.time(),
                ),
            )
        await conn.commit()

    async def get_receipt(self, request_id: str) -> RouteReceipt | None:
        """Fetch a RouteReceipt by request_id."""
        rec, _owner = await self.get_receipt_with_owner(request_id)
        return rec

    async def get_receipt_with_owner(
        self, request_id: str
    ) -> tuple[RouteReceipt, str] | tuple[None, None]:
        """Fetch a RouteReceipt together with its owner namespace."""
        conn = self._require_conn()
        async with conn.execute(
            "SELECT receipt_json, owner_ns FROM receipts WHERE request_id = ?", (request_id,)
        ) as cursor:
            row = await cursor.fetchone()
            if row is None:
                return None, None
            return RouteReceipt.model_validate_json(row["receipt_json"]), str(row["owner_ns"])

    async def list_recent_receipts(
        self, limit: int = 20, owner_ns: str | None = None
    ) -> list[dict[str, Any]]:
        """List recent receipt summaries, scoped to owner_ns when provided."""
        conn = self._require_conn()
        if owner_ns is not None:
            async with conn.execute(
                """
                SELECT request_id, query, template_id, shadow_cost, latency_ms,
                       confidence_final, abstained, cached, created_at
                FROM receipts
                WHERE owner_ns = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (owner_ns, limit),
            ) as cursor:
                rows = await cursor.fetchall()
                return [dict(r) for r in rows]
        async with conn.execute(
            """
            SELECT request_id, query, template_id, shadow_cost, latency_ms,
                   confidence_final, abstained, cached, created_at
            FROM receipts
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def save_feedback(self, request_id: str, rating: str, comment: str | None = None) -> None:
        """Save user feedback for a request."""
        conn = self._require_conn()
        await conn.execute(
            "INSERT INTO feedback (request_id, rating, comment, created_at) VALUES (?, ?, ?, ?)",
            (request_id, rating, comment, time.time()),
        )
        await conn.commit()

    async def save_bandit_state(self, state: BanditState) -> None:
        """Persist the singleton bandit state."""
        conn = self._require_conn()
        await conn.execute(
            """
            INSERT INTO bandit_state (id, state_json, updated_at)
            VALUES (1, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                state_json = excluded.state_json,
                updated_at = excluded.updated_at
            """,
            (state.model_dump_json(), time.time()),
        )
        await conn.commit()

    async def load_bandit_state(self) -> BanditState | None:
        """Load the persisted bandit state if present."""
        conn = self._require_conn()
        async with conn.execute("SELECT state_json FROM bandit_state WHERE id = 1") as cursor:
            row = await cursor.fetchone()
            if row is None:
                return None
            return BanditState.model_validate_json(row["state_json"])

    async def save_benchmark_run(
        self,
        run_id: str,
        system_id: str,
        split: str,
        git_commit: str | None,
        summary: dict[str, Any],
        result_path: str,
    ) -> None:
        """Record metadata for a benchmark run."""
        conn = self._require_conn()
        await conn.execute(
            """
            INSERT OR REPLACE INTO benchmark_runs (
                run_id, system_id, split, git_commit, summary_json, result_path, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (run_id, system_id, split, git_commit, json.dumps(summary), result_path, time.time()),
        )
        await conn.commit()
