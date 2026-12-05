"""NeuroRoute — Node runner registry.

Maps executable DAG NodeTypes to async runner functions wired to KeyPool and
LocalRetriever. Note: OCR and STT are handled out-of-band in `/api/upload`,
and `VISION_LLM` is currently unimplemented.
"""

from __future__ import annotations

from backend.core.executor import NodeExecutor
from backend.core.types import NodeType
from backend.nodes.llm import make_llm_runner
from backend.nodes.retrieve import LocalRetriever, make_retrieve_runner
from backend.nodes.self_consistency import make_self_consistency_runner
from backend.nodes.tool import run_tool_node
from backend.nodes.verify import make_verify_runner
from backend.providers.key_pool import KeyPool


def build_node_runners(
    key_pool: KeyPool,
    retriever: LocalRetriever | None = None,
) -> dict[NodeType, NodeExecutor]:
    """Assemble the standard node runner map."""
    ret = retriever or LocalRetriever()
    return {
        NodeType.LLM: make_llm_runner(key_pool),
        NodeType.RETRIEVE: make_retrieve_runner(ret),
        NodeType.VERIFY: make_verify_runner(key_pool),
        NodeType.SELF_CONSISTENCY: make_self_consistency_runner(key_pool),
        NodeType.TOOL: run_tool_node,
    }
