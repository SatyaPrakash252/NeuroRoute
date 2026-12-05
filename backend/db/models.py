"""NeuroRoute — SQLite schema definitions.

Stores:
- requests & route receipts
- individual node execution runs
- user feedback (for bandit updates)
- bandit state snapshots
- benchmark run summaries
"""

from __future__ import annotations

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS receipts (
    request_id TEXT PRIMARY KEY,
    owner_ns TEXT NOT NULL DEFAULT 'global',
    query TEXT NOT NULL,
    answer TEXT,
    template_id TEXT NOT NULL,
    shadow_cost REAL NOT NULL DEFAULT 0.0,
    latency_ms REAL NOT NULL DEFAULT 0.0,
    tokens_in INTEGER NOT NULL DEFAULT 0,
    tokens_out INTEGER NOT NULL DEFAULT 0,
    confidence_final REAL,
    abstained INTEGER NOT NULL DEFAULT 0,
    cached INTEGER NOT NULL DEFAULT 0,
    receipt_json TEXT NOT NULL,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS node_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT NOT NULL,
    node_id TEXT NOT NULL,
    node_type TEXT NOT NULL,
    status TEXT NOT NULL,
    provider TEXT,
    model_id TEXT,
    latency_ms REAL NOT NULL DEFAULT 0.0,
    tokens_in INTEGER NOT NULL DEFAULT 0,
    tokens_out INTEGER NOT NULL DEFAULT 0,
    shadow_cost REAL NOT NULL DEFAULT 0.0,
    error TEXT,
    created_at REAL NOT NULL,
    FOREIGN KEY (request_id) REFERENCES receipts(request_id)
);

CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT NOT NULL,
    rating TEXT NOT NULL,
    comment TEXT,
    created_at REAL NOT NULL,
    FOREIGN KEY (request_id) REFERENCES receipts(request_id)
);

CREATE TABLE IF NOT EXISTS bandit_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    state_json TEXT NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS benchmark_runs (
    run_id TEXT PRIMARY KEY,
    system_id TEXT NOT NULL,
    split TEXT NOT NULL,
    git_commit TEXT,
    summary_json TEXT NOT NULL,
    result_path TEXT NOT NULL,
    created_at REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_receipts_created_at ON receipts(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_node_runs_request_id ON node_runs(request_id);
"""
