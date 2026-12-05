"""NeuroRoute — Core data contracts.

Every type here is the single source of truth. TypeScript types are generated
from these Pydantic models via scripts/generate_types.py.
"""

from __future__ import annotations

import time
import uuid
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class RiskLevel(StrEnum):
    """Risk classification for a query."""

    LOW = "low"
    MED = "med"
    HIGH = "high"


class NodeType(StrEnum):
    """Types of nodes that can appear in a pathway DAG."""

    LLM = "llm"
    RETRIEVE = "retrieve"
    VERIFY = "verify"
    SELF_CONSISTENCY = "self_consistency"
    TOOL = "tool"
    CACHE = "cache"
    OCR = "ocr"  # Handled out-of-band via POST /api/upload (not emitted by planner)
    STT = "stt"  # Handled out-of-band via POST /api/upload (not emitted by planner)
    VISION_LLM = "vision_llm"  # Unimplemented placeholder (reserved in enum only)


class NodeStatus(StrEnum):
    """Execution status of a DAG node."""

    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    ERROR = "error"
    TIMEOUT = "timeout"
    SKIPPED = "skipped"


class Tier(StrEnum):
    """Model tiers, cheapest to most expensive."""

    T0 = "T0"  # No LLM: cache/tool only
    T1 = "T1"  # Small / fast
    T2 = "T2"  # Medium
    T3 = "T3"  # Large / reasoning
    V = "V"  # Verifier (different model family)


class ProviderName(StrEnum):
    """Supported inference providers."""

    GOOGLE_AI = "google_ai"
    GROQ = "groq"
    OPENROUTER = "openrouter"
    LOCAL = "local"  # For local tools, embeddings, etc.


# ---------------------------------------------------------------------------
# Complexity Estimator
# ---------------------------------------------------------------------------


class ComplexitySignals(BaseModel):
    """Output of the Complexity Estimator — characterises a single request."""

    difficulty: float = Field(
        ge=0.0, le=1.0, description="Estimated difficulty 0=trivial, 1=hardest"
    )
    risk: RiskLevel = Field(description="Risk classification")
    p_retrieval: float = Field(ge=0.0, le=1.0, description="Probability that retrieval is needed")
    p_tool: float = Field(ge=0.0, le=1.0, description="Probability that a tool is needed")
    modalities: list[str] = Field(default_factory=list, description="e.g. ['text','image','audio']")
    est_tokens: int = Field(ge=0, description="Estimated output tokens")
    domain_flags: list[str] = Field(default_factory=list, description="e.g. ['medical','legal']")
    embedding: list[float] | None = Field(
        default=None, exclude=True, description="Query embedding (not serialised to API)"
    )


# ---------------------------------------------------------------------------
# Budget & Policy
# ---------------------------------------------------------------------------


class Budget(BaseModel):
    """Per-request computational budget."""

    max_shadow_cost: float = Field(
        default=0.05, ge=0.0, description="Max shadow $ for this request"
    )
    max_latency_ms: float = Field(default=15000.0, ge=0.0, description="Max end-to-end latency ms")
    max_escalations: int = Field(default=2, ge=0, description="Max escalation steps")


class PolicyDial(BaseModel):
    """The budget dial: 0.0 = cheapest/fastest, 1.0 = highest quality."""

    quality_bias: float = Field(default=0.5, ge=0.0, le=1.0)


# ---------------------------------------------------------------------------
# Pathway Plan (DAG)
# ---------------------------------------------------------------------------


class DAGNode(BaseModel):
    """A single node in the execution DAG."""

    id: str = Field(description="Unique node identifier within this plan")
    type: NodeType
    tier: Tier | None = Field(default=None, description="For LLM/verify nodes: which tier")
    config: dict[str, Any] = Field(default_factory=dict, description="Node-specific config")
    depends_on: list[str] = Field(default_factory=list, description="IDs of predecessor nodes")


class StopPolicy(BaseModel):
    """When the controller should stop, escalate, or abstain."""

    confidence_thresholds: dict[str, float] = Field(
        default_factory=lambda: {"low": 0.6, "med": 0.75, "high": 0.9},
        description="Min confidence to stop, keyed by risk level",
    )
    value_ratio_threshold: float = Field(
        default=0.1,
        description="Min expected-gain / expected-cost to justify escalation",
    )
    allow_abstain: bool = Field(default=True)


class PathwayPlan(BaseModel):
    """Complete execution plan for a single request."""

    request_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:16])
    signals: ComplexitySignals
    budget: Budget
    nodes: list[DAGNode]
    stop_policy: StopPolicy = Field(default_factory=StopPolicy)
    template_id: str = Field(description="Which template was selected, e.g. 'T2_rag_medium'")
    planner_version: str = Field(default="v0.1.0")
    created_at: float = Field(default_factory=time.time)


# ---------------------------------------------------------------------------
# Node Results
# ---------------------------------------------------------------------------


class NodeSignals(BaseModel):
    """Confidence-relevant signals produced by a node."""

    logprob_mean: float | None = None
    agreement: float | None = None  # Self-consistency agreement ratio
    support: float | None = None  # Verifier support score 0-1
    tool_match: float | None = None  # Calculator vs LLM agreement
    entailment: float | None = None  # Retrieval grounding score


class NodeResult(BaseModel):
    """Outcome of executing a single DAG node."""

    model_config = ConfigDict(protected_namespaces=())

    id: str
    type: NodeType
    status: NodeStatus
    latency_ms: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    shadow_cost: float = 0.0
    output: str | None = None
    output_ref: str | None = Field(default=None, description="Reference to stored output")
    signals: NodeSignals = Field(default_factory=NodeSignals)
    provider: ProviderName | None = None
    model_id: str | None = None
    error: str | None = None
    started_at: float | None = None
    finished_at: float | None = None


# ---------------------------------------------------------------------------
# Confidence & Escalation
# ---------------------------------------------------------------------------


class ConfidenceReport(BaseModel):
    """Calibrated confidence estimate with component breakdown."""

    final: float = Field(ge=0.0, le=1.0, description="Final calibrated confidence")
    raw: float = Field(ge=0.0, le=1.0, description="Pre-calibration confidence")
    components: dict[str, float] = Field(default_factory=dict, description="Signal name → value")
    calibrated: bool = Field(default=False, description="Whether calibration was applied")
    ece: float | None = Field(default=None, description="ECE if measured on this run")


class Escalation(BaseModel):
    """Record of a single escalation decision."""

    reason: str
    from_template: str
    to_template: str
    confidence_before: float
    confidence_after: float | None = None
    cost_of_escalation: float = 0.0


# ---------------------------------------------------------------------------
# Counterfactual
# ---------------------------------------------------------------------------


class Counterfactual(BaseModel):
    """What the fixed pipeline (B3) would have cost on this same query."""

    fixed_cost: float = Field(description="Shadow $ for the fixed pipeline")
    fixed_latency: float = Field(description="Latency ms for the fixed pipeline")
    savings_pct: float = Field(description="Cost savings percentage")
    latency_savings_pct: float = Field(default=0.0, description="Latency savings percentage")
    source: Literal["measured", "estimated"] = Field(
        description="'measured' if we ran B3 on this query; 'estimated' if extrapolated"
    )


# ---------------------------------------------------------------------------
# Route Receipt (the full trace)
# ---------------------------------------------------------------------------


class ReceiptTotals(BaseModel):
    """Aggregate metrics for a completed request."""

    shadow_cost: float = 0.0
    latency_ms: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    nodes_executed: int = 0


class RouteReceipt(BaseModel):
    """Complete trace of how NeuroRoute handled a request.

    Every response includes this. It's the explainability artefact.
    """

    request_id: str
    query: str = Field(description="Original query (PII-redacted)")
    answer: str | None = None
    plans: list[PathwayPlan] = Field(description="Initial plan + any re-plans after escalation")
    node_results: list[NodeResult] = Field(default_factory=list)
    escalations: list[Escalation] = Field(default_factory=list)
    totals: ReceiptTotals = Field(default_factory=ReceiptTotals)
    confidence: ConfidenceReport | None = None
    counterfactual: Counterfactual | None = None
    provenance: list[str] = Field(default_factory=list, description="Data sources cited")
    flags: list[str] = Field(
        default_factory=list, description="e.g. ['cached','replayed','abstained']"
    )
    created_at: float = Field(default_factory=time.time)
    git_commit: str | None = None


# ---------------------------------------------------------------------------
# API Request/Response types
# ---------------------------------------------------------------------------


class RouteRequest(BaseModel):
    """Native API request to /api/route."""

    messages: list[dict[str, Any]] = Field(description="Chat messages [{role, content}]")
    budget: Budget | None = None
    policy: PolicyDial | None = None
    persona: str | None = Field(default=None, description="e.g. 'helpdesk','student','triage'")
    request_id: str | None = None
    stream: bool = False
    force_template: str | None = Field(
        default=None, description="Optional template override (e.g. T3_large_verify for Arena)"
    )
    replay: bool = Field(
        default=False, description="When true, replay matching recorded run from /bench/results"
    )


class RouteResponse(BaseModel):
    """Native API response from /api/route."""

    request_id: str
    answer: str
    receipt: RouteReceipt
    model: str = Field(description="Primary model used (for display)")


class FeedbackRequest(BaseModel):
    """User feedback on a response — fed to the bandit."""

    request_id: str
    rating: Literal["up", "down"]
    comment: str | None = None


# ---------------------------------------------------------------------------
# OpenAI-compatible types (subset)
# ---------------------------------------------------------------------------


class ChatMessage(BaseModel):
    """OpenAI-compatible chat message."""

    role: Literal["system", "user", "assistant"]
    content: str | list[dict[str, Any]]  # text or multimodal content parts


class ChatCompletionRequest(BaseModel):
    """OpenAI-compatible /v1/chat/completions request."""

    model: str = Field(default="neuroroute-auto", description="Ignored; NeuroRoute picks the model")
    messages: list[ChatMessage]
    temperature: float | None = None
    max_tokens: int | None = None
    stream: bool = False
    # NeuroRoute extensions
    x_neuroroute_budget: Budget | None = Field(default=None, alias="x-neuroroute-budget")
    x_neuroroute_policy: PolicyDial | None = Field(default=None, alias="x-neuroroute-policy")


class ChatCompletionChoice(BaseModel):
    """OpenAI-compatible response choice."""

    index: int = 0
    message: ChatMessage
    finish_reason: str = "stop"


class UsageStats(BaseModel):
    """OpenAI-compatible usage stats."""

    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class ChatCompletionResponse(BaseModel):
    """OpenAI-compatible /v1/chat/completions response."""

    id: str = Field(default_factory=lambda: f"chatcmpl-{uuid.uuid4().hex[:12]}")
    object: str = "chat.completion"
    created: int = Field(default_factory=lambda: int(time.time()))
    model: str = "neuroroute-auto"
    choices: list[ChatCompletionChoice]
    usage: UsageStats
    # NeuroRoute extensions (also sent as headers)
    x_neuroroute_receipt_id: str | None = None
    x_neuroroute_shadow_cost: float | None = None
    x_neuroroute_confidence: float | None = None
    x_neuroroute_template: str | None = None


# ---------------------------------------------------------------------------
# SSE event types
# ---------------------------------------------------------------------------


class SSENodeEvent(BaseModel):
    """Server-sent event for live DAG visualisation."""

    event_type: Literal["node_start", "node_complete", "node_error", "escalation", "done"]
    request_id: str
    node_id: str | None = None
    node_type: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)
    timestamp: float = Field(default_factory=time.time)


# ---------------------------------------------------------------------------
# Benchmark types
# ---------------------------------------------------------------------------


class BenchmarkQuery(BaseModel):
    """A single query in the benchmark dataset."""

    id: str
    dataset: str
    category: str
    query: str
    reference_answer: str | None = None
    reference_options: list[str] | None = None  # For multi-choice
    context: str | None = None  # For RAG datasets
    metadata: dict[str, Any] = Field(default_factory=dict)


class BenchmarkResult(BaseModel):
    """Result of running one system on one query."""

    query_id: str
    system_id: str
    answer: str | None = None
    correct: bool | None = None
    score: float | None = None  # 0-1 for partial credit
    shadow_cost: float = 0.0
    latency_ms: float = 0.0
    tokens_total: int = 0
    template_used: str | None = None
    escalations: int = 0
    confidence: float | None = None
    abstained: bool = False
    error: str | None = None


class BenchmarkRun(BaseModel):
    """A complete benchmark run — stored to /bench/results/."""

    run_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    system_id: str
    split: str  # "train", "val", "test"
    timestamp: float = Field(default_factory=time.time)
    git_commit: str | None = None
    results: list[BenchmarkResult]
    summary: dict[str, Any] = Field(default_factory=dict)  # Computed metrics


# ---------------------------------------------------------------------------
# Bandit types
# ---------------------------------------------------------------------------


class BanditArm(BaseModel):
    """State of one arm in the contextual bandit."""

    arm_id: str  # template_id
    pulls: int = 0
    total_reward: float = 0.0
    avg_reward: float = 0.0
    # LinUCB params stored as lists for JSON serialisation
    theta: list[float] = Field(default_factory=list)
    A_inv_diag: list[float] = Field(default_factory=list)  # Simplified diagonal


class BanditState(BaseModel):
    """Full state of the contextual bandit."""

    algorithm: str = "LinUCB"
    alpha: float = 1.0  # Exploration parameter
    context_dim: int = 0
    arms: dict[str, BanditArm] = Field(default_factory=dict)
    total_rounds: int = 0
    updated_at: float = Field(default_factory=time.time)


# ---------------------------------------------------------------------------
# Provider types
# ---------------------------------------------------------------------------


class ProviderStatus(BaseModel):
    """Health status of a single provider."""

    name: ProviderName
    healthy: bool = True
    circuit_open: bool = False
    requests_today: int = 0
    tokens_today: int = 0
    last_error: str | None = None
    last_success_at: float | None = None
    last_error_at: float | None = None


class TierConfig(BaseModel):
    """Configuration for a single tier from tiers.yaml."""

    tier: Tier
    providers: list[ProviderName]
    models: dict[str, str] = Field(description="provider_name → model_id")
    max_tokens: int = 2048
    temperature: float = 0.3
    shadow_input_per_1m: float = 0.0
    shadow_output_per_1m: float = 0.0
