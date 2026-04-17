"""SQLite-backed results store. All topologies write here; cross-topology comparison is one query."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

import aiosqlite

from core.topology import RunResult

log = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id              TEXT PRIMARY KEY,
    topology            TEXT NOT NULL,
    problem_id          TEXT NOT NULL,
    success             INTEGER NOT NULL,
    output              TEXT,
    cost_usd            REAL NOT NULL,
    tokens_used         INTEGER NOT NULL,
    message_count       INTEGER NOT NULL,
    wall_time_s         REAL NOT NULL,
    topology_metrics    TEXT,
    model_versions_used TEXT,
    error               TEXT,
    created_at          TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_topology ON runs (topology);
CREATE INDEX IF NOT EXISTS idx_success  ON runs (success);
"""


class ResultStore:
    """
    Async SQLite store for RunResult objects.

    Usage:
        store = await ResultStore.open("results.db")
        await store.save(result)
        rows = await store.query(topology="hierarchy")
        summary = await store.compare("hierarchy", "swarm")
        await store.close()
    """

    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    @classmethod
    async def open(cls, db_path: str = "results.db") -> "ResultStore":
        db = await aiosqlite.connect(db_path)
        await db.executescript(_SCHEMA)
        await db.commit()
        return cls(db)

    async def close(self) -> None:
        await self._db.close()

    async def save(self, result: RunResult) -> None:
        await self._db.execute(
            """
            INSERT OR REPLACE INTO runs
            (run_id, topology, problem_id, success, output, cost_usd, tokens_used,
             message_count, wall_time_s, topology_metrics, model_versions_used,
             error, created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                result.run_id,
                result.topology,
                result.problem_id,
                int(result.success),
                json.dumps(result.output) if result.output is not None else None,
                result.cost_usd,
                result.tokens_used,
                len(result.messages),
                result.wall_time_s,
                json.dumps(result.topology_metrics),
                json.dumps(result.model_versions_used),
                result.error,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        await self._db.commit()

    async def query(
        self,
        topology: str | None = None,
        success: bool | None = None,
        limit: int = 500,
    ) -> list[dict]:
        clauses, params = [], []
        if topology:
            clauses.append("topology = ?")
            params.append(topology)
        if success is not None:
            clauses.append("success = ?")
            params.append(int(success))
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        params.append(limit)

        async with self._db.execute(
            f"SELECT * FROM runs {where} ORDER BY created_at DESC LIMIT ?", params
        ) as cursor:
            cols = [d[0] for d in cursor.description]
            return [dict(zip(cols, row)) async for row in cursor]

    async def compare(self, topology_a: str, topology_b: str) -> dict:
        """Side-by-side aggregate comparison of two topologies."""
        result = {}
        for topo in (topology_a, topology_b):
            async with self._db.execute(
                """
                SELECT
                    COUNT(*)                         AS n,
                    AVG(success)                     AS success_rate,
                    AVG(wall_time_s)                 AS avg_latency_s,
                    SUM(cost_usd)                    AS total_cost_usd,
                    AVG(cost_usd)                    AS avg_cost_usd,
                    AVG(tokens_used)                 AS avg_tokens,
                    AVG(message_count)               AS avg_messages
                FROM runs WHERE topology = ?
                """,
                (topo,),
            ) as cursor:
                row = await cursor.fetchone()
                if row:
                    result[topo] = dict(zip(
                        ["n", "success_rate", "avg_latency_s",
                         "total_cost_usd", "avg_cost_usd", "avg_tokens", "avg_messages"],
                        row,
                    ))
        return result

    async def topology_summary(self) -> list[dict]:
        """One row per topology with aggregate stats — for the flagship comparison table."""
        async with self._db.execute(
            """
            SELECT
                topology,
                COUNT(*)        AS runs,
                AVG(success)    AS success_rate,
                AVG(wall_time_s) AS avg_latency_s,
                AVG(cost_usd)   AS avg_cost_usd
            FROM runs
            GROUP BY topology
            ORDER BY topology
            """
        ) as cursor:
            cols = [d[0] for d in cursor.description]
            return [dict(zip(cols, row)) async for row in cursor]
