"""Gemini API provider using google-genai Interactions API with deterministic offline fallback."""

from __future__ import annotations

from contextlib import contextmanager
import logging
import re
import threading
import time
from typing import Any, Dict, Iterator, List, Literal, Optional

from pydantic import BaseModel, Field, ValidationError, field_validator

from backend.core.temporal_engine import extract_date_mentions
from backend.models.memory import ExtractedFact, ExtractionResult, MemoryRecord, MemoryStatus
from backend.models.source import SourceRecord
from backend.providers.base import BaseReasoningProvider

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Pydantic schemas for Gemini Structured Output
# ---------------------------------------------------------------------------
class _ExtractedFactListSchema(BaseModel):
    facts: List[ExtractedFact] = Field(default_factory=list)


class _ConflictAnalysisSchema(BaseModel):
    relation: str = Field(
        description="One of: SAME_FACT, UPDATE, CONTRADICTION, CONTEXT_DIFFERENCE, UNRELATED, UNCERTAIN"
    )
    can_coexist: bool = Field(default=False)
    reason: str = Field(description="Concise explanation grounded in the two statements.")


QueryIntentLiteral = Literal["current", "historical", "timeline", "uncertain", "general"]


class _QueryIntentSchema(BaseModel):
    """Structured query understanding schema inferred by Gemini."""

    entity: Optional[str] = Field(
        default=None,
        description="Primary subject entity mentioned in the question, or null if none.",
    )
    attribute: Optional[str] = Field(
        default=None,
        description="Requested attribute or relationship in concise snake_case, inferred open-endedly from the question.",
    )
    time_reference: Optional[str] = Field(
        default=None,
        description="Explicit date, month, year, or temporal period referenced in the question, or null if none.",
    )
    context: Optional[str] = Field(
        default=None,
        description="Optional scope or context (e.g. production, development, consultant), or null if unspecified.",
    )
    intent: QueryIntentLiteral = Field(
        description="Query intent: current, historical, timeline, uncertain, or general."
    )

    @field_validator("entity", "attribute", "time_reference", "context", mode="before")
    @classmethod
    def _clean_optional_str(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        if not isinstance(v, str):
            raise ValueError("Field must be a string or null")
        stripped = v.strip()
        return stripped or None

    @field_validator("intent", mode="before")
    @classmethod
    def _normalize_intent(cls, v: Any) -> str:
        if not isinstance(v, str):
            raise ValueError("intent must be a string")
        return v.strip().lower()


class _AnswerSchema(BaseModel):
    """Structured answerability and evidence-grounded answer output from Gemini."""

    answer: str = Field(
        default="",
        description="Answer grounded strictly in evidence_memory_ids, or clear insufficient-evidence message when answerable is false.",
    )
    answerable: bool = Field(
        description="True only if the supplied retrieved_memories directly establish an answer; false otherwise."
    )
    evidence_memory_ids: List[str] = Field(
        default_factory=list,
        description="Exact memory_id strings from retrieved_memories that directly support the answer. Empty when answerable is false.",
    )
    reasoning_summary: str = Field(
        default="",
        description="Concise explanation of why the selected memories support or fail to support the question.",
    )

    @field_validator("answer", "reasoning_summary", mode="before")
    @classmethod
    def _clean_text(cls, v: Any) -> str:
        if v is None:
            return ""
        if not isinstance(v, str):
            raise ValueError("Field must be a string")
        return v.strip()

    @field_validator("evidence_memory_ids", mode="before")
    @classmethod
    def _clean_evidence_ids(cls, v: Any) -> List[str]:
        if v is None:
            return []
        if not isinstance(v, list):
            raise ValueError("evidence_memory_ids must be a list")
        cleaned: List[str] = []
        seen = set()
        for item in v:
            if not isinstance(item, str):
                raise ValueError("Each evidence memory ID must be a string")
            s = item.strip()
            if s and s not in seen:
                seen.add(s)
                cleaned.append(s)
        return cleaned


class _GroundedAnswerSchema(BaseModel):
    """Final answer schema generated strictly from Python-validated evidence records."""

    answer: str = Field(
        min_length=1,
        description="Accurate answer grounded strictly in the validated memories provided.",
    )

    @field_validator("answer", mode="before")
    @classmethod
    def _clean_answer(cls, v: Any) -> str:
        if not isinstance(v, str) or not v.strip():
            raise ValueError("Final answer must be a non-empty string")
        return v.strip()


# ---------------------------------------------------------------------------
# Deterministic Attribute Normalization & Rule-Based Parser
# ---------------------------------------------------------------------------
ATTRIBUTE_SYNONYMS = {
    "python": "python_version",
    "python version": "python_version",
    "py version": "python_version",
    "primary programming language": "primary_programming_language",
    "main programming language": "primary_programming_language",
    "programming language": "primary_programming_language",
    "primary language": "primary_programming_language",
    "os": "operating_system",
    "operating system": "operating_system",
    "ubuntu": "operating_system",
    "linux": "operating_system",
    "cloud region": "cloud_region",
    "deployment region": "deployment_region",
    "region": "deployment_region",
    "deployed in": "deployment_region",
    "deployed": "deployment_region",
    "hosted in": "deployment_region",
    "works at": "employer",
    "worked at": "employer",
    "employer": "employer",
    "company": "employer",
    "job": "employer",
    "works in": "work_location",
    "worked in": "work_location",
    "lives in": "residence",
    "located in": "location",
    "location": "location",
    "database": "database",
    "databases": "database",
    "db": "database",
    "status": "status",
    "role": "role",
    "title": "role",
    "lead": "project_lead",
    "leader": "project_lead",
    "project lead": "project_lead",
    "project leader": "project_lead",
    "original lead": "project_lead",
    "original project lead": "project_lead",
    "initial lead": "project_lead",
    "initial project lead": "project_lead",
    "first lead": "project_lead",
    "first project lead": "project_lead",
    "former lead": "project_lead",
    "former project lead": "project_lead",
    "previous lead": "project_lead",
    "previous project lead": "project_lead",
    "past lead": "project_lead",
    "past project lead": "project_lead",
    "prior lead": "project_lead",
    "prior project lead": "project_lead",
    "team lead": "team_lead",
    "team leader": "team_lead",
    "original team lead": "team_lead",
    "previous team lead": "team_lead",
    "former team lead": "team_lead",
    "tech lead": "tech_lead",
    "technical lead": "tech_lead",
    "engineering lead": "engineering_lead",
    "design lead": "design_lead",
    "product lead": "product_lead",
    "project owner": "project_owner",
    "service owner": "service_owner",
    "product owner": "product_owner",
    "owner": "owner",
    "project manager": "project_manager",
    "engineering manager": "engineering_manager",
    "manager": "manager",
    "maintainer": "maintainer",
    "backend framework": "backend_framework",
    "frontend": "frontend_framework",
    "frontend framework": "frontend_framework",
    "frontend library": "frontend_framework",
    "frontend tech": "frontend_framework",
    "frontend technology": "frontend_framework",
    "frontend stack": "frontend_framework",
    "ui framework": "frontend_framework",
    "client framework": "frontend_framework",
    "framework": "framework",
    "deployment platform": "deployment_platform",
    "cloud platform": "deployment_platform",
    "hosting platform": "deployment_platform",
    "hosted on": "deployment_platform",
    "developer count": "developer_count",
    "developers count": "developer_count",
    "number of developers": "developer_count",
    "headcount": "developer_count",
    "team size": "developer_count",
    "developer headcount": "developer_count",
    "start date": "start_date",
    "port": "port",
}

ROLE_HOLDER_ATTRIBUTES = frozenset({"role", "title", "position", "job_title", "job_role"})
RELATIONAL_TARGET_KINDS = frozenset(
    {
        "project",
        "team",
        "service",
        "system",
        "product",
        "initiative",
        "platform",
        "application",
        "app",
        "module",
        "department",
        "organization",
        "company",
        "org",
        "program",
    }
)
RELATIONAL_ROLE_MAP = {
    "lead": "project_lead",
    "leader": "project_lead",
    "project lead": "project_lead",
    "project leader": "project_lead",
    "original lead": "project_lead",
    "original project lead": "project_lead",
    "initial lead": "project_lead",
    "initial project lead": "project_lead",
    "first lead": "project_lead",
    "first project lead": "project_lead",
    "former lead": "project_lead",
    "former project lead": "project_lead",
    "previous lead": "project_lead",
    "previous project lead": "project_lead",
    "past lead": "project_lead",
    "past project lead": "project_lead",
    "prior lead": "project_lead",
    "prior project lead": "project_lead",
    "team lead": "team_lead",
    "team leader": "team_lead",
    "original team lead": "team_lead",
    "previous team lead": "team_lead",
    "former team lead": "team_lead",
    "tech lead": "tech_lead",
    "technical lead": "tech_lead",
    "engineering lead": "engineering_lead",
    "design lead": "design_lead",
    "product lead": "product_lead",
    "owner": "owner",
    "project owner": "project_owner",
    "service owner": "service_owner",
    "product owner": "product_owner",
    "manager": "manager",
    "project manager": "project_manager",
    "engineering manager": "engineering_manager",
    "maintainer": "maintainer",
    "director": "director",
    "head": "head",
    "lead engineer": "lead_engineer",
    "architect": "architect",
    "coordinator": "coordinator",
}
INVERTIBLE_VERB_ROLE_ATTRS = {
    "leads": "project_lead",
    "lead": "project_lead",
    "led": "project_lead",
    "lead_of": "project_lead",
    "manages": "manager",
    "manage": "manager",
    "managed": "manager",
    "owns": "owner",
    "owned": "owner",
    "heads": "head",
    "headed": "head",
    "maintains": "maintainer",
    "maintain": "maintainer",
    "maintained": "maintainer",
}
_ROLE_PHRASE_PATTERN = "|".join(
    sorted((re.escape(k) for k in RELATIONAL_ROLE_MAP), key=len, reverse=True)
)

UNCERTAINTY_MARKERS = (
    "maybe", "might", "possibly", "perhaps", "allegedly",
    "rumored", "rumour", "unconfirmed", "uncertain", "probably", "could be",
)

UPDATE_MARKERS = (
    "migrated", "migrate", "upgraded", "upgrade", "switched", "switch",
    "moved to", "transitioned", "replaced", "replaced by", "succeeded by",
    "updated to", "changed to", "promoted to",
    "now uses", "now runs", "now works", "now led", "now leads",
    "now manages", "now owns", "corrected", "correction:",
)

HISTORICAL_MARKERS = (
    "previously", "formerly", "used to", "in the past", "before",
    "earlier", "worked at", "worked in", "ran ", "was using",
)

NEGATION_MARKERS = (
    "no longer", "is not", "are not", "isn't", "aren't",
    "stopped using", "decommissioned", "deprecated", "inactive", "offline",
)

CONTEXT_KEYWORDS = {
    "production": ("production", "prod"),
    "development": ("development", "dev"),
    "staging": ("staging", "stage"),
    "testing": ("testing", "qa", "test environment"),
    "consultant": ("consultant", "consulting", "advisor", "contractor", "part-time"),
    "full_time": ("full-time", "full time", "permanent employee", "full-time employee"),
    "part_time": ("part-time", "part time"),
    "freelance": ("freelance", "freelancer"),
    "personal": ("personal", "home"),
    "work": ("work", "office", "corporate"),
}

_ENVIRONMENT_CONTEXT_KEYS = frozenset({"production", "development", "staging", "testing"})
_NON_ENVIRONMENT_CONTEXTS = frozenset(
    {
        "frontend",
        "backend",
        "database",
        "framework",
        "ui",
        "frontend_framework",
        "backend_framework",
        "primary_programming_language",
        "deployment_platform",
        "tech_stack",
        "stack",
        "layer",
    }
)
_ROLE_DEVELOPMENT_CLAUSE_RE = re.compile(
    r"\b(?:leads?|led|manages?|managed|heads?|headed|oversees?|oversaw|directs?|directed|runs?)\s+"
    r"(?:the\s+)?(?:development|engineering)\s+(?:of|for|on)\b",
    re.IGNORECASE,
)


def _has_scoped_environment_cue(lowered: str, patterns: tuple[str, ...]) -> bool:
    for pat in patterns:
        escaped = re.escape(pat)
        if re.search(
            rf"(?:\b(?:in|for|under|during|on)\s+(?:the\s+)?{escaped}\b"
            rf"|\b{escaped}\s+(?:environment|env|server|cluster|instance|deployment|setup|mode|tier|uses|runs)\b"
            rf"|^\s*{escaped}\b)",
            lowered,
        ):
            return True
    return False


def normalize_snake_case(raw_attr: Optional[str]) -> Optional[str]:
    """Generically convert any attribute or relationship phrase into lowercase snake_case."""
    if not raw_attr or not isinstance(raw_attr, str):
        return None
    text = raw_attr.strip()
    if not text:
        return None
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", text)
    text = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", text)
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text or None


def _sanitize_error_message(exc: Exception, secret: str = "") -> str:
    msg = f"{type(exc).__name__}: {exc}"
    if secret:
        msg = msg.replace(secret, "[REDACTED]")
    msg = re.sub(r"AIza[0-9A-Za-z\-_]{10,}", "[REDACTED]", msg)
    return msg


def normalize_attribute_name(raw_attr: str) -> str:
    snake = normalize_snake_case(raw_attr)
    if not snake:
        return ""
    spaced = snake.replace("_", " ")
    if spaced in ATTRIBUTE_SYNONYMS:
        return ATTRIBUTE_SYNONYMS[spaced]
    if snake in ATTRIBUTE_SYNONYMS:
        return ATTRIBUTE_SYNONYMS[snake]
    return snake


def infer_context_from_text(
    text: str,
    explicit_context: Optional[str] = None,
    attribute: Optional[str] = None,
) -> str:
    lowered = (text or "").lower()
    attr_norm = normalize_snake_case(attribute) if attribute else None

    if explicit_context and explicit_context.strip() and explicit_context.strip().lower() != "general":
        norm_explicit = normalize_snake_case(explicit_context) or "general"
        # Reject attribute/component words (e.g. "frontend") leaked into context unless explicitly an env
        is_component_leak = norm_explicit in _NON_ENVIRONMENT_CONTEXTS or (
            attr_norm and norm_explicit == attr_norm
        )
        # Reject "development" when clause is about leading/managing the development of an entity
        is_role_dev_false_positive = (
            norm_explicit == "development"
            and _ROLE_DEVELOPMENT_CLAUSE_RE.search(lowered) is not None
            and not _has_scoped_environment_cue(lowered, CONTEXT_KEYWORDS["development"])
        )
        if not is_component_leak and not is_role_dev_false_positive:
            return norm_explicit

    for ctx_name, patterns in CONTEXT_KEYWORDS.items():
        if ctx_name in _ENVIRONMENT_CONTEXT_KEYS:
            if ctx_name == "development" and _ROLE_DEVELOPMENT_CLAUSE_RE.search(lowered):
                if not _has_scoped_environment_cue(lowered, patterns):
                    continue
            if _has_scoped_environment_cue(lowered, patterns):
                return ctx_name
        else:
            for pat in patterns:
                if re.search(rf"\b{re.escape(pat)}\b", lowered):
                    return ctx_name
    return "general"


_QUERY_TEMPORAL_PREFIXES = (
    "original_",
    "initial_",
    "former_",
    "previous_",
    "prior_",
    "past_",
    "historical_",
    "current_",
    "present_",
    "latest_",
)
_TEMPORAL_PROTECTED_SUFFIXES = frozenset({"content", "value", "text", "name", "timestamp"})
_CURRENT_TIME_REFERENCES = frozenset(
    {
        "current",
        "currently",
        "now",
        "present",
        "presently",
        "today",
        "right now",
        "as of now",
        "at present",
        "active",
        "latest",
    }
)
_QUESTION_STOP_CAPS = {
    "what", "when", "where", "who", "which", "how",
    "does", "did", "is", "was", "are", "were", "tell", "show", "list",
}
_POSSESSIVE_SUBUNIT_RE = re.compile(
    r"\b([A-Z][A-Za-z0-9_-]*(?:\s+[A-Z][A-Za-z0-9_-]*)*)(?:'s|\u2019s|s'|s\u2019)\s+"
    r"([A-Za-z0-9_-]+(?:\s+[A-Za-z0-9_-]+){0,2}\s+(?:team|squad|group|unit|division|department))\b"
)
_OF_SUBUNIT_RE = re.compile(
    r"\b(?:the\s+)?((?:[A-Za-z0-9_-]+)\s+(?:team|squad|group|unit|division|department))\s+of\s+"
    r"([A-Z][A-Za-z0-9_-]*(?:\s+[A-Z][A-Za-z0-9_-]*)*)\b",
    re.IGNORECASE,
)


def is_current_time_reference(value: Optional[str]) -> bool:
    """Return True if a time reference merely refers to the present/current state."""
    if not value or not isinstance(value, str):
        return False
    cleaned = re.sub(r"[\s_-]+", " ", value.strip().lower()).strip()
    return cleaned in _CURRENT_TIME_REFERENCES


def normalize_query_attribute(raw_attr: Optional[str]) -> Optional[str]:
    """Canonicalize query attributes while stripping redundant temporal modifier prefixes."""
    if not raw_attr or not isinstance(raw_attr, str):
        return None
    canon = normalize_attribute_name(raw_attr)
    if not canon:
        return None
    for prefix in _QUERY_TEMPORAL_PREFIXES:
        if canon.startswith(prefix):
            remainder = canon[len(prefix):].strip("_")
            if remainder and remainder not in _TEMPORAL_PROTECTED_SUFFIXES:
                return normalize_attribute_name(remainder) or remainder
    return canon


def _extract_possessive_subunit(question: str) -> Optional[tuple[str, str, str]]:
    """Extract (<parent>, <scope_unit>, '<parent> <scope_unit>') if present."""
    if not question:
        return None
    normalized_q = question.replace("\u2019", "'").replace("\u2018", "'")
    m = _POSSESSIVE_SUBUNIT_RE.search(normalized_q)
    if m:
        raw_parent = m.group(1)
        if m.group(0).lower().startswith(f"{raw_parent.lower()}s' "):
            raw_parent = f"{raw_parent}s"
        scope_unit = m.group(2).strip()
        full_fmt = f"{raw_parent}'s {scope_unit}"
    else:
        m_of = _OF_SUBUNIT_RE.search(normalized_q)
        if not m_of:
            return None
        scope_unit = m_of.group(1).strip()
        raw_parent = m_of.group(2).strip()
        full_fmt = f"{raw_parent} {scope_unit}"

    parent_tokens = raw_parent.split()
    while parent_tokens and parent_tokens[0].lower() in _QUESTION_STOP_CAPS:
        parent_tokens.pop(0)
    if not parent_tokens:
        return None
    parent = " ".join(parent_tokens)
    if m:
        full_fmt = f"{parent}'s {scope_unit}"
    else:
        full_fmt = f"{parent} {scope_unit}"
    return parent, scope_unit, full_fmt


def _align_possessive_subunit_query(question: str, parsed: Dict[str, Any]) -> Dict[str, Any]:
    """Keep possessive sub-unit teams/units intact across entity, attribute, and context."""
    subunit = _extract_possessive_subunit(question)
    if not subunit:
        return parsed
    parent, scope_unit, full_subunit = subunit
    parent_key = re.sub(r"[^a-z0-9]+", " ", parent.lower()).strip()
    ent_key = re.sub(r"[^a-z0-9]+", " ", str(parsed.get("entity") or "").lower()).strip()
    full_key = re.sub(r"[^a-z0-9]+", " ", full_subunit.lower()).strip()

    if not ent_key or ent_key == parent_key or ent_key == full_key:
        parsed["entity"] = full_subunit
        scope_snake = normalize_snake_case(scope_unit) or ""
        scope_prefix = re.sub(r"_(?:team|squad|group|unit|division|department)$", "", scope_snake)
        ctx = normalize_snake_case(parsed.get("context"))
        if ctx and (ctx == scope_snake or (scope_prefix and ctx == scope_prefix)):
            parsed["context"] = None

        attr = normalize_snake_case(parsed.get("attribute")) or ""
        if _infer_target_kind(full_subunit) == "team" and (
            attr in ("project_lead", "team_lead", "lead")
            or (scope_snake and attr == f"{scope_snake}_lead")
            or (scope_prefix and attr in (f"{scope_prefix}_team_lead", f"{scope_prefix}_lead"))
        ):
            parsed["attribute"] = "team_lead"
    return parsed


def _clean_relational_target(raw_target: str) -> str:
    cleaned = re.sub(
        r"^(?:the\s+)?(?:development|engineering|design|product|technical\s+work|work)\s+(?:of|for|on)\s+",
        "",
        (raw_target or "").strip(),
        flags=re.IGNORECASE,
    )
    return cleaned.strip(" .;,")


def _infer_target_kind(target_entity: str) -> Optional[str]:
    low = (target_entity or "").strip().lower()
    if re.search(r"\b(?:team|squad|group)\b$", low):
        return "team"
    return None


def infer_entity_type(entity_name: str, text: str) -> str:
    ent_low = entity_name.lower()
    if re.search(r"\b(?:team|squad|group)\b$", ent_low):
        return "team"
    if any(w in ent_low for w in ("project", "initiative", "program")):
        return "project"
    if any(w in ent_low for w in ("server", "machine", "node", "cluster", "host", "instance", "vm")):
        return "server"
    if any(w in ent_low for w in ("service", "api", "app", "backend", "frontend", "database", "db")):
        return "service"
    if any(w in ent_low for w in ("company", "org", "corp", "inc", "llc", "team")):
        return "organization"

    lowered = f"{entity_name} {text}".lower()
    if any(w in lowered for w in ("server", "machine", "node", "cluster", "host", "instance", "vm")):
        return "server"
    if any(w in lowered for w in ("service", "api", "app", "backend", "frontend", "database", "db")):
        return "service"
    if any(w in lowered for w in ("works at", "worked at", "employee", "consultant", "lives in", "manager", "engineer")):
        return "person"
    if any(w in lowered for w in ("company", "org", "corp", "inc", "llc", "team")):
        return "organization"
    return "general"


def normalize_role_for_target(role_text: str, target_kind: Optional[str] = None) -> str:
    """Normalize a relational role phrase to a canonical snake_case target attribute."""
    cleaned = re.sub(r"[\s_\-]+", " ", (role_text or "").strip().lower()).strip()
    mapped = RELATIONAL_ROLE_MAP.get(cleaned)
    if not mapped:
        return normalize_attribute_name(role_text)
    if mapped == "project_lead" and target_kind == "team":
        return "team_lead"
    return mapped


def _preserve_source_span(candidate: str, source_text: str) -> str:
    if not candidate or not source_text:
        return candidate
    m = re.search(rf"(?<!\w){re.escape(candidate)}(?!\w)", source_text, flags=re.IGNORECASE)
    return m.group(0).strip() if m else candidate.strip()


def _reconstruct_target_entity(
    target_val: str,
    target_kind: str,
    source_text: str,
) -> str:
    val = target_val.strip()
    kind = target_kind.strip().lower()
    if not val:
        return val
    if val.lower().startswith(f"{kind} ") or val.lower() == kind:
        return _preserve_source_span(val, source_text)
    if source_text:
        m = re.search(rf"\b({re.escape(kind)}\s+{re.escape(val)})\b", source_text, flags=re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return _preserve_source_span(val, source_text)


def _same_entity_surface(ent_a: str, ent_b: str) -> bool:
    a = re.sub(r"[^a-z0-9]+", " ", ent_a.lower()).strip()
    b = re.sub(r"[^a-z0-9]+", " ", ent_b.lower()).strip()
    return bool(a and a == b)


def _clauses_match_for_pair(
    fact_a: ExtractedFact,
    fact_b: ExtractedFact,
    total_facts: int,
    source_text: str = "",
) -> bool:
    if fact_a.raw_clause and fact_b.raw_clause:
        return fact_a.raw_clause.strip() == fact_b.raw_clause.strip()
    if total_facts == 2:
        return True
    if source_text:
        for sent in re.split(r"[;\n]+|\.(?!\d)(?:\s+|$)", source_text):
            low = sent.lower()
            if fact_a.entity.lower() in low and fact_b.value.lower() in low:
                return True
    return False


def normalize_relational_facts(
    facts: List[ExtractedFact],
    source_text: str = "",
) -> List[ExtractedFact]:
    """Consolidate mis-split role+target extractions and normalize inverse relational attributions."""
    if not facts:
        return []

    consumed_indices: set[int] = set()
    consolidated: Dict[int, ExtractedFact] = {}

    for i, fa in enumerate(facts):
        if i in consumed_indices:
            continue
        fa_attr = fa.attribute.strip().lower()
        if fa_attr not in ROLE_HOLDER_ATTRIBUTES:
            continue
        role_key = re.sub(r"[\s_\-]+", " ", fa.value.strip().lower()).strip()
        if role_key not in RELATIONAL_ROLE_MAP:
            continue

        for j, fb in enumerate(facts):
            if j == i or j in consumed_indices:
                continue
            if not _same_entity_surface(fa.entity, fb.entity):
                continue
            if not _clauses_match_for_pair(fa, fb, len(facts), source_text):
                continue
            fb_attr = fb.attribute.strip().lower()
            if fb_attr not in RELATIONAL_TARGET_KINDS:
                continue

            clause_ref = fa.raw_clause or fb.raw_clause or source_text
            target_entity = _reconstruct_target_entity(fb.value, fb_attr, clause_ref)
            person_value = _preserve_source_span(fa.entity, clause_ref)
            canon_attr = normalize_role_for_target(fa.value, target_kind=fb_attr)
            merged_context = (
                fa.context
                if fa.context and fa.context != "general"
                else (fb.context if fb.context and fb.context != "general" else "general")
            )
            ent_type = (
                fb_attr
                if fb_attr in {"project", "service", "organization"}
                else ("organization" if fb_attr == "team" else infer_entity_type(target_entity, clause_ref))
            )
            merged_fact = ExtractedFact(
                entity=target_entity,
                entity_type=ent_type,
                attribute=canon_attr,
                value=person_value,
                relationship=canon_attr,
                context=merged_context,
                valid_from=fa.valid_from or fb.valid_from,
                valid_to=fa.valid_to or fb.valid_to,
                is_historical=fa.is_historical or fb.is_historical,
                is_explicit_update=fa.is_explicit_update or fb.is_explicit_update,
                is_negation=fa.is_negation or fb.is_negation,
                is_uncertain=fa.is_uncertain or fb.is_uncertain,
                extraction_confidence=max(fa.extraction_confidence, fb.extraction_confidence),
                raw_clause=fa.raw_clause or fb.raw_clause or (source_text if len(facts) == 2 else None),
            )
            consolidated[min(i, j)] = merged_fact
            consumed_indices.add(i)
            consumed_indices.add(j)
            break

    output: List[ExtractedFact] = []
    for idx, fact in enumerate(facts):
        if idx in consolidated:
            output.append(consolidated[idx])
            continue
        if idx in consumed_indices:
            continue

        attr_low = fact.attribute.strip().lower()
        clause_ref = fact.raw_clause or source_text

        # Single-fact inverted value: "<Person> | role/description | the lead of <Target>"
        if attr_low in ROLE_HOLDER_ATTRIBUTES or attr_low in {"description", "attribute_value"}:
            m_rel = re.fullmatch(
                rf"(?:(?:the|a|an)\s+)?({_ROLE_PHRASE_PATTERN})\s+(?:of|for|on)\s+(.+)",
                fact.value.strip(),
                flags=re.IGNORECASE,
            )
            if m_rel:
                role_phrase = m_rel.group(1)
                target_entity = _clean_value_trailing_clauses(m_rel.group(2))
                if target_entity:
                    canon_attr = normalize_role_for_target(role_phrase)
                    fact = fact.model_copy(
                        update={
                            "entity": target_entity,
                            "entity_type": infer_entity_type(target_entity, clause_ref or target_entity),
                            "attribute": canon_attr,
                            "value": _preserve_source_span(fact.entity, clause_ref),
                            "relationship": canon_attr,
                        }
                    )
                    output.append(fact)
                    continue

        # Single-fact active verb attribute: "<Person> | leads/manages/owns | <Target>"
        if attr_low in {"leads", "lead_of", "manages", "owns", "heads", "maintains"}:
            canon_attr = INVERTIBLE_VERB_ROLE_ATTRS[attr_low]
            cleaned_target = _clean_relational_target(fact.value)
            target_entity = _preserve_source_span(cleaned_target, clause_ref)
            fact = fact.model_copy(
                update={
                    "entity": target_entity,
                    "entity_type": infer_entity_type(target_entity, clause_ref or target_entity),
                    "attribute": canon_attr,
                    "value": _preserve_source_span(fact.entity, clause_ref),
                    "relationship": canon_attr,
                }
            )

        output.append(fact)

    return output


def _strip_leading_temporal_clause(sentence: str) -> str:
    # Strip leading "On March 1, " or "In January, " so entity pattern matching works cleanly
    cleaned = re.sub(
        r"^(?:on|in|since|as of|until|by)\s+[A-Za-z0-9,\-\s]{3,24},\s+",
        "",
        sentence.strip(),
        flags=re.IGNORECASE,
    )
    # Strip trailing temporal prepositions for clean value capture
    return cleaned.strip()


def _clean_value_trailing_clauses(val: str) -> str:
    # Remove trailing date / month / role / context phrases that were already parsed separately
    val = re.sub(
        r"\s+(?:on|since|as of|starting|from)\s+(?:\d{4}-\d{2}-\d{2}|(?:january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s*\d{4})?)\b.*$",
        "",
        val,
        flags=re.IGNORECASE,
    )
    val = re.sub(
        r"\s+(?:in|during)\s+(?:january|february|march|april|may|june|july|august|september|october|november|december)(?:\s+\d{4})?\b.*$",
        "",
        val,
        flags=re.IGNORECASE,
    )
    val = re.sub(
        r"\s+in\s+(?:production|prod|development|dev|staging|stage|testing|qa|test environment)\b.*$",
        "",
        val,
        flags=re.IGNORECASE,
    )
    val = re.sub(
        r"\s+as\s+(?:a|an)\s+(?:consultant|advisor|contractor|full-time employee|part-time employee|employee|freelancer)\b.*$",
        "",
        val,
        flags=re.IGNORECASE,
    )
    return val.strip(" .;,")


def _infer_attribute_from_value(val: str, verb_hint: str = "") -> str:
    low = val.lower()
    if "python" in low:
        return "python_version"
    if any(os_name in low for os_name in ("ubuntu", "debian", "centos", "rhel", "alpine", "windows", "macos", "linux")):
        return "operating_system"
    if any(db_name in low for db_name in ("postgres", "postgresql", "mysql", "sqlite", "mongodb", "redis")):
        return "database"
    if verb_hint in ("deployed in", "hosted in"):
        return "deployment_region"
    if verb_hint in ("works at", "worked at"):
        return "employer"
    if verb_hint in ("works in", "worked in"):
        return "work_location"
    if verb_hint in ("lives in",):
        return "residence"
    if verb_hint in ("located in",):
        return "location"
    if "version" in low:
        return "version"
    return "attribute_value"


def _extract_version_value(raw_val: str) -> tuple[str, Optional[str]]:
    """If value is 'Python 3.12', return ('3.12', 'python_version') when appropriate."""
    m = re.match(r"^(?:python)\s+(?:version\s+)?([0-9]+(?:\.[0-9]+)*)$", raw_val.strip(), re.IGNORECASE)
    if m:
        return m.group(1), "python_version"
    return raw_val.strip(), None


_ANAPHORIC_SUBJECTS = frozenset(
    {
        "it",
        "its",
        "this",
        "their",
        "the project",
        "the system",
        "the service",
        "the app",
        "the application",
        "the platform",
        "the initiative",
    }
)


def _resolve_anaphoric_subject(subject: str, active_subject: Optional[str]) -> str:
    cleaned = subject.strip()
    if active_subject and cleaned.lower() in _ANAPHORIC_SUBJECTS:
        return active_subject
    return cleaned


def _extract_start_date_value(date_phrase: str, reference_date: Optional[str] = None) -> tuple[Optional[str], Optional[str]]:
    """Return (display_value, valid_from_iso) for 'January 2026' or '2026-01-15'."""
    dates = extract_date_mentions(date_phrase, reference_date=reference_date)
    if dates:
        return dates[0], dates[0]
    from backend.core.temporal_engine import MONTHS
    from datetime import datetime, timezone

    m_mo = re.search(
        r"\b(january|february|march|april|may|june|july|august|september|october|november|december)\s*(\d{4})?\b",
        date_phrase,
        flags=re.IGNORECASE,
    )
    if m_mo:
        mo = MONTHS[m_mo.group(1).lower()]
        yr = (
            int(m_mo.group(2))
            if m_mo.group(2)
            else (int(reference_date[:4]) if reference_date and len(reference_date) >= 4 else datetime.now(timezone.utc).year)
        )
        return f"{yr:04d}-{mo:02d}", f"{yr:04d}-{mo:02d}-01"
    return None, None


def extract_facts_deterministic(text: str, reference_date: Optional[str] = None) -> ExtractionResult:
    """Deterministic fallback extractor for natural-language statements."""
    if not text or not text.strip():
        return ExtractionResult(facts=[], extraction_method="rule_based")

    # Split into sentences cleanly while preserving decimal numbers like 3.10,
    # and split contrastive environment clauses like "..., while its staging environment uses SQLite."
    raw_sentences = re.split(r"[;\n]+|\.(?!\d)(?:\s+|$)|,\s+while\s+", text.strip(), flags=re.IGNORECASE)
    facts: List[ExtractedFact] = []
    active_subject: Optional[str] = None

    for raw_sent in raw_sentences:
        sent = raw_sent.strip()
        if not sent or sent.endswith("?") or not re.search(r"[A-Za-z0-9]", sent):
            continue

        lowered = sent.lower()
        dates = extract_date_mentions(sent, reference_date=reference_date)
        valid_from = dates[0] if dates else None
        valid_to = None

        is_uncertain = any(re.search(rf"\b{re.escape(m)}\b", lowered) for m in UNCERTAINTY_MARKERS)
        is_explicit_update = any(m in lowered for m in UPDATE_MARKERS)
        is_historical = any(m in lowered for m in HISTORICAL_MARKERS)
        is_negation = any(m in lowered for m in NEGATION_MARKERS)

        # Check explicit "until <date>" -> valid_to
        m_until = re.search(
            r"\buntil\s+(\d{4}-\d{2}-\d{2}|(?:january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)\s+\d{1,2}(?:,?\s*\d{4})?)",
            sent,
            flags=re.IGNORECASE,
        )
        if m_until:
            until_dates = extract_date_mentions(m_until.group(1), reference_date=reference_date)
            if until_dates:
                valid_to = until_dates[0]
                if valid_from == valid_to:
                    valid_from = None
                is_historical = True

        # Check "in <Month>" without day for historical/past-tense statements
        if not valid_from and (
            is_historical or re.search(r"\b(?:used|ran|had|was|were|worked|lived|deployed|started|launched)\b", lowered)
        ):
            m_month_in = re.search(
                r"\bin\s+(january|february|march|april|may|june|july|august|september|october|november|december)(?:\s+(\d{4}))?\b",
                lowered,
            )
            if m_month_in:
                from backend.core.temporal_engine import MONTHS
                from datetime import datetime, timezone
                mo = MONTHS[m_month_in.group(1)]
                yr = int(m_month_in.group(2)) if m_month_in.group(2) else (
                    int(reference_date[:4]) if reference_date and len(reference_date) >= 4 else datetime.now(timezone.utc).year
                )
                valid_from = f"{yr:04d}-{mo:02d}-01"

        context = infer_context_from_text(sent)
        cleaned = _strip_leading_temporal_clause(sent)
        # Remove leading uncertainty words and correction prefixes for cleaner entity parsing
        cleaned_no_hedge = re.sub(
            r"^(?:correction\s*:|actually\s*,|maybe|perhaps|allegedly|rumored that|it is rumored that|possibly|probably)\s+",
            "",
            cleaned,
            flags=re.IGNORECASE,
        ).strip()

        extracted: Optional[ExtractedFact] = None

        # Relational Pattern R1: "<Person> is/was [currently] (the|a|an) <role> of/for/on <Target>"
        m_role_of = re.match(
            rf"^(.+?)\s+(?:is|was|are)\s+(?:(not|no longer)\s+)?(?:(?:currently|now|previously|formerly|also)\s+)?(?:the|a|an)\s+({_ROLE_PHRASE_PATTERN})\s+(?:of|for|on)\s+(.+)$",
            cleaned_no_hedge,
            flags=re.IGNORECASE,
        )
        if m_role_of:
            person_val = m_role_of.group(1).strip()
            neg_part = m_role_of.group(2)
            role_phrase = m_role_of.group(3).strip()
            target_ent = _resolve_anaphoric_subject(_clean_value_trailing_clauses(m_role_of.group(4)), active_subject)
            if target_ent and person_val:
                canon_attr = normalize_role_for_target(role_phrase, target_kind=_infer_target_kind(target_ent))
                extracted = ExtractedFact(
                    entity=target_ent,
                    entity_type=infer_entity_type(target_ent, sent),
                    attribute=canon_attr,
                    value=person_val,
                    relationship=canon_attr,
                    context=context,
                    valid_from=valid_from,
                    valid_to=valid_to,
                    is_historical=is_historical or (" was " in f" {cleaned_no_hedge.lower()} "),
                    is_explicit_update=is_explicit_update,
                    is_negation=is_negation or bool(neg_part),
                    is_uncertain=is_uncertain,
                    extraction_confidence=0.60 if is_uncertain else 0.90,
                    raw_clause=sent,
                )

        # Relational Pattern R2: "(The|Current|Former|Previous) <role> of/for/on <Target> is/was <Person>"
        if extracted is None:
            m_role_head = re.match(
                rf"^(?:the|current|former|previous)\s+({_ROLE_PHRASE_PATTERN})\s+(?:of|for|on)\s+(.+?)\s+(?:is|was)\s+(?:(not|no longer)\s+)?(?:(?:currently|now|previously|formerly)\s+)?(.+)$",
                cleaned_no_hedge,
                flags=re.IGNORECASE,
            )
            if m_role_head:
                role_phrase = m_role_head.group(1).strip()
                target_ent = _resolve_anaphoric_subject(m_role_head.group(2).strip(), active_subject)
                neg_part = m_role_head.group(3)
                person_val = _clean_value_trailing_clauses(m_role_head.group(4))
                if target_ent and person_val:
                    canon_attr = normalize_role_for_target(role_phrase, target_kind=_infer_target_kind(target_ent))
                    extracted = ExtractedFact(
                        entity=target_ent,
                        entity_type=infer_entity_type(target_ent, sent),
                        attribute=canon_attr,
                        value=person_val,
                        relationship=canon_attr,
                        context=context,
                        valid_from=valid_from,
                        valid_to=valid_to,
                        is_historical=is_historical or (" was " in f" {cleaned_no_hedge.lower()} ") or cleaned_no_hedge.lower().startswith("former "),
                        is_explicit_update=is_explicit_update,
                        is_negation=is_negation or bool(neg_part),
                        is_uncertain=is_uncertain,
                        extraction_confidence=0.60 if is_uncertain else 0.90,
                        raw_clause=sent,
                    )

        # Relational Pattern R4 (passive): "<Target> is/was [not] led/managed/owned/headed/maintained by <Person>"
        if extracted is None:
            m_passive_rel = re.match(
                r"^(.+?)\s+(?:is|was|are)\s+(?:(not|no longer)\s+)?(?:(?:currently|now|previously|formerly)\s+)?(led|managed|owned|headed|maintained)\s+by\s+(.+)$",
                cleaned_no_hedge,
                flags=re.IGNORECASE,
            )
            if m_passive_rel:
                target_ent = _resolve_anaphoric_subject(m_passive_rel.group(1).strip(), active_subject)
                neg_part = m_passive_rel.group(2)
                verb = m_passive_rel.group(3).lower()
                person_val = _clean_value_trailing_clauses(m_passive_rel.group(4))
                if target_ent and person_val:
                    base_attr = INVERTIBLE_VERB_ROLE_ATTRS[verb]
                    canon_attr = "team_lead" if base_attr == "project_lead" and _infer_target_kind(target_ent) == "team" else base_attr
                    extracted = ExtractedFact(
                        entity=target_ent,
                        entity_type=infer_entity_type(target_ent, sent),
                        attribute=canon_attr,
                        value=person_val,
                        relationship=canon_attr,
                        context=context,
                        valid_from=valid_from,
                        valid_to=valid_to,
                        is_historical=is_historical or (" was " in f" {cleaned_no_hedge.lower()} "),
                        is_explicit_update=is_explicit_update,
                        is_negation=is_negation or bool(neg_part),
                        is_uncertain=is_uncertain,
                        extraction_confidence=0.60 if is_uncertain else 0.90,
                        raw_clause=sent,
                    )

        # Relational Pattern R3 (active verb): "<Person> leads/manages/owns/heads/maintains [the development of] <Target>"
        if extracted is None:
            m_active_rel = re.match(
                r"^(.+?)\s+(?:(?:currently|now|previously|formerly|also)\s+)?(leads|lead|led|manages|manage|managed|owns|owned|heads|headed|maintains|maintained)\s+(?!to\b)(.+)$",
                cleaned_no_hedge,
                flags=re.IGNORECASE,
            )
            if m_active_rel:
                person_val = m_active_rel.group(1).strip()
                verb = m_active_rel.group(2).lower()
                raw_target = _clean_relational_target(_clean_value_trailing_clauses(m_active_rel.group(3)))
                target_ent = _resolve_anaphoric_subject(raw_target, active_subject)
                if target_ent and person_val:
                    base_attr = INVERTIBLE_VERB_ROLE_ATTRS[verb]
                    canon_attr = "team_lead" if base_attr == "project_lead" and _infer_target_kind(target_ent) == "team" else base_attr
                    past_verb = verb in ("led", "managed", "owned", "headed", "maintained") and not is_explicit_update
                    extracted = ExtractedFact(
                        entity=target_ent,
                        entity_type=infer_entity_type(target_ent, sent),
                        attribute=canon_attr,
                        value=person_val,
                        relationship=canon_attr,
                        context=context,
                        valid_from=valid_from,
                        valid_to=valid_to,
                        is_historical=is_historical or past_verb,
                        is_explicit_update=is_explicit_update or (" now " in f" {lowered} "),
                        is_negation=is_negation,
                        is_uncertain=is_uncertain,
                        extraction_confidence=0.60 if is_uncertain else 0.89,
                        raw_clause=sent,
                    )

        # Relational Pattern R5 (paragraph context): "<Person> is/was [the] <role>" when active_subject is set
        if extracted is None and active_subject:
            m_para_role = re.match(
                rf"^(.+?)\s+(?:is|was)\s+(?:(not|no longer)\s+)?(?:(?:currently|now|previously|formerly)\s+)?(?:the|a|an)\s+({_ROLE_PHRASE_PATTERN})$",
                cleaned_no_hedge,
                flags=re.IGNORECASE,
            )
            if m_para_role:
                person_val = m_para_role.group(1).strip()
                neg_part = m_para_role.group(2)
                role_phrase = m_para_role.group(3).strip()
                canon_attr = normalize_role_for_target(role_phrase)
                extracted = ExtractedFact(
                    entity=active_subject,
                    entity_type=infer_entity_type(active_subject, sent),
                    attribute=canon_attr,
                    value=person_val,
                    relationship=canon_attr,
                    context=context,
                    valid_from=valid_from,
                    valid_to=valid_to,
                    is_historical=is_historical or (" was " in f" {cleaned_no_hedge.lower()} "),
                    is_explicit_update=is_explicit_update,
                    is_negation=is_negation or bool(neg_part),
                    is_uncertain=is_uncertain,
                    extraction_confidence=0.58 if is_uncertain else 0.88,
                    raw_clause=sent,
                )

        # Pattern 1: "<Entity> migrated/upgraded/switched/changed from <OldVal> to <NewVal>" or "replaced <OldVal> with <NewVal>"
        m_mig_from_to = re.match(
            r"^(.+?)\s+(?:has\s+)?(?:migrated|upgraded|switched|moved|transitioned|changed|updated)\s+from\s+(.+?)\s+to\s+(.+)$",
            cleaned_no_hedge,
            flags=re.IGNORECASE,
        ) or re.match(
            r"^(.+?)\s+(?:has\s+)?replaced\s+(.+?)\s+with\s+(.+)$",
            cleaned_no_hedge,
            flags=re.IGNORECASE,
        )
        if m_mig_from_to:
            ent = _resolve_anaphoric_subject(
                re.sub(r"^(?:in|for)\s+(?:production|prod|staging|stage|development|dev|testing|qa)\s*,\s*", "", m_mig_from_to.group(1).strip(), flags=re.IGNORECASE),
                active_subject,
            )
            old_raw = _clean_value_trailing_clauses(m_mig_from_to.group(2))
            new_raw = _clean_value_trailing_clauses(m_mig_from_to.group(3))
            new_val, attr_hint = _extract_version_value(new_raw)
            old_val, old_attr_hint = _extract_version_value(old_raw)
            attr = attr_hint or old_attr_hint or _infer_attribute_from_value(new_raw)
            extracted = ExtractedFact(
                entity=ent,
                entity_type=infer_entity_type(ent, sent),
                attribute=attr,
                value=new_val,
                previous_value=old_val,
                context=context,
                valid_from=valid_from,
                valid_to=valid_to,
                is_historical=False,
                is_explicit_update=True,
                is_negation=is_negation,
                is_uncertain=is_uncertain,
                extraction_confidence=0.60 if is_uncertain else 0.92,
                raw_clause=sent,
            )

        # Pattern 2: "<Entity> migrated/upgraded/switched/updated to <NewVal>"
        if extracted is None:
            m_mig_to = re.match(
                r"^(.+?)\s+(?:has\s+)?(?:migrated|upgraded|switched|moved|transitioned|changed|updated)\s+to\s+(.+)$",
                cleaned_no_hedge,
                flags=re.IGNORECASE,
            )
            if m_mig_to:
                ent = m_mig_to.group(1).strip()
                new_raw = _clean_value_trailing_clauses(m_mig_to.group(2))
                new_val, attr_hint = _extract_version_value(new_raw)
                attr = attr_hint or _infer_attribute_from_value(new_raw)
                extracted = ExtractedFact(
                    entity=ent,
                    entity_type=infer_entity_type(ent, sent),
                    attribute=attr,
                    value=new_val,
                    context=context,
                    valid_from=valid_from,
                    valid_to=valid_to,
                    is_historical=False,
                    is_explicit_update=True,
                    is_negation=is_negation,
                    is_uncertain=is_uncertain,
                    extraction_confidence=0.60 if is_uncertain else 0.90,
                    raw_clause=sent,
                )

        # Pattern 3: "<Entity> (previously|formerly)? works/worked at/in <Val>"
        if extracted is None:
            m_work = re.match(
                r"^(.+?)\s+(?:(?:previously|formerly)\s+)?(?:(works|worked|lives|lived))\s+(at|in)\s+(.+)$",
                cleaned_no_hedge,
                flags=re.IGNORECASE,
            )
            if m_work:
                ent = m_work.group(1).strip()
                verb = f"{m_work.group(2).lower()} {m_work.group(3).lower()}"
                raw_val = _clean_value_trailing_clauses(m_work.group(4))
                attr = _infer_attribute_from_value(raw_val, verb_hint=verb.replace("worked", "works").replace("lived", "lives"))
                if m_work.group(2).lower() in ("worked", "lived"):
                    is_historical = True
                extracted = ExtractedFact(
                    entity=ent,
                    entity_type=infer_entity_type(ent, sent),
                    attribute=attr,
                    value=raw_val,
                    relationship=verb,
                    context=context,
                    valid_from=valid_from,
                    valid_to=valid_to,
                    is_historical=is_historical,
                    is_explicit_update=is_explicit_update,
                    is_negation=is_negation,
                    is_uncertain=is_uncertain,
                    extraction_confidence=0.58 if is_uncertain else 0.88,
                    raw_clause=sent,
                )

        # Pattern 4: "<Entity> is/was (not)? deployed/hosted/located in <Val>"
        if extracted is None:
            m_deploy = re.match(
                r"^(.+?)\s+(?:is|was|are)\s+(?:(not|no longer)\s+)?(?:currently\s+)?(deployed|hosted|located|based)\s+(in|at|on)\s+(.+)$",
                cleaned_no_hedge,
                flags=re.IGNORECASE,
            )
            if m_deploy:
                ent = _resolve_anaphoric_subject(m_deploy.group(1), active_subject)
                neg_part = m_deploy.group(2)
                verb = m_deploy.group(3).lower()
                prep = m_deploy.group(4).lower()
                raw_val = _clean_value_trailing_clauses(m_deploy.group(5))
                if verb in ("deployed", "hosted"):
                    attr = "deployment_platform" if prep == "on" else "deployment_region"
                else:
                    attr = "location"
                extracted = ExtractedFact(
                    entity=ent,
                    entity_type=infer_entity_type(ent, sent),
                    attribute=attr,
                    value=raw_val,
                    context=context,
                    valid_from=valid_from,
                    valid_to=valid_to,
                    is_historical=is_historical or (" was " in f" {cleaned_no_hedge.lower()} "),
                    is_explicit_update=is_explicit_update,
                    is_negation=is_negation or bool(neg_part),
                    is_uncertain=is_uncertain,
                    extraction_confidence=0.58 if is_uncertain else 0.89,
                    raw_clause=sent,
                )

        # Pattern 4b: "<Team/Agent> deployed/hosted (it|this|the project|...) on/in <Val>"
        if extracted is None and active_subject:
            m_agent_deploy = re.match(
                r"^.+?\s+(?:has\s+)?(deployed|hosted)\s+(it|this|the project|the system|the service|the app|the platform|the initiative)\s+(in|at|on)\s+(.+)$",
                cleaned_no_hedge,
                flags=re.IGNORECASE,
            )
            if m_agent_deploy:
                prep = m_agent_deploy.group(3).lower()
                raw_val = _clean_value_trailing_clauses(m_agent_deploy.group(4))
                attr = "deployment_platform" if prep == "on" else "deployment_region"
                if raw_val:
                    extracted = ExtractedFact(
                        entity=active_subject,
                        entity_type=infer_entity_type(active_subject, sent),
                        attribute=attr,
                        value=raw_val,
                        context=context,
                        valid_from=valid_from,
                        valid_to=valid_to,
                        is_historical=is_historical,
                        is_explicit_update=is_explicit_update,
                        is_negation=is_negation,
                        is_uncertain=is_uncertain,
                        extraction_confidence=0.58 if is_uncertain else 0.88,
                        raw_clause=sent,
                    )

        # Pattern 4c: "<Entity> was started/launched/created/founded/initiated in <Month Year / Date>"
        if extracted is None:
            m_started = re.match(
                r"^(.+?)\s+(?:was|were)\s+(?:started|launched|created|founded|initiated)\s+(?:in|on)\s+(.+)$",
                cleaned_no_hedge,
                flags=re.IGNORECASE,
            )
            if m_started:
                ent = _resolve_anaphoric_subject(m_started.group(1), active_subject)
                start_val, start_vf = _extract_start_date_value(m_started.group(2), reference_date=reference_date)
                if ent and start_val:
                    extracted = ExtractedFact(
                        entity=ent,
                        entity_type=infer_entity_type(ent, sent),
                        attribute="start_date",
                        value=start_val,
                        context=context,
                        valid_from=valid_from or start_vf,
                        valid_to=valid_to,
                        is_historical=False,
                        is_explicit_update=False,
                        is_negation=is_negation,
                        is_uncertain=is_uncertain,
                        extraction_confidence=0.60 if is_uncertain else 0.90,
                        raw_clause=sent,
                    )

        # Pattern 4d: "<Val> is/are used for/as <Entity's/its> frontend" or "(The) frontend of <Entity> is built using <Val>"
        if extracted is None:
            m_fe_passive = re.match(
                r"^(.+?)\s+(?:is|are|was)\s+(?:currently\s+)?used\s+(?:for|as|in)\s+(?:(.+?)'s\s+|(its|their|the)\s+)?frontend(?:\s+(?:of|for)\s+(.+))?$",
                cleaned_no_hedge,
                flags=re.IGNORECASE,
            )
            if m_fe_passive:
                fe_val = _clean_value_trailing_clauses(m_fe_passive.group(1))
                fe_target_raw = (
                    m_fe_passive.group(2)
                    or m_fe_passive.group(4)
                    or m_fe_passive.group(3)
                    or ""
                ).strip()
                fe_ent = _resolve_anaphoric_subject(fe_target_raw, active_subject)
                if fe_ent and fe_val and fe_ent.lower() not in _ANAPHORIC_SUBJECTS:
                    extracted = ExtractedFact(
                        entity=fe_ent,
                        entity_type=infer_entity_type(fe_ent, sent),
                        attribute="frontend_framework",
                        value=fe_val,
                        context=infer_context_from_text(sent, attribute="frontend_framework"),
                        valid_from=valid_from,
                        valid_to=valid_to,
                        is_historical=is_historical or (" was " in f" {cleaned_no_hedge.lower()} "),
                        is_explicit_update=is_explicit_update,
                        is_negation=is_negation,
                        is_uncertain=is_uncertain,
                        extraction_confidence=0.60 if is_uncertain else 0.90,
                        raw_clause=sent,
                    )

        if extracted is None:
            m_fe_built = re.match(
                r"^(?:the\s+)?frontend(?:\s+framework)?\s+(?:of|for)\s+(.+?)\s+(?:is|are|was)\s+(?:built\s+(?:using|with)|using|powered\s+by)\s+(.+)$",
                cleaned_no_hedge,
                flags=re.IGNORECASE,
            )
            if m_fe_built:
                fe_ent = _resolve_anaphoric_subject(m_fe_built.group(1).strip(), active_subject)
                fe_val = _clean_value_trailing_clauses(m_fe_built.group(2))
                if fe_ent and fe_val and fe_ent.lower() not in _ANAPHORIC_SUBJECTS:
                    extracted = ExtractedFact(
                        entity=fe_ent,
                        entity_type=infer_entity_type(fe_ent, sent),
                        attribute="frontend_framework",
                        value=fe_val,
                        context=infer_context_from_text(sent, attribute="frontend_framework"),
                        valid_from=valid_from,
                        valid_to=valid_to,
                        is_historical=is_historical or (" was " in f" {cleaned_no_hedge.lower()} "),
                        is_explicit_update=is_explicit_update,
                        is_negation=is_negation,
                        is_uncertain=is_uncertain,
                        extraction_confidence=0.60 if is_uncertain else 0.90,
                        raw_clause=sent,
                    )

        # Pattern 5b: "<Entity/Its> <env> environment uses/runs <Val>"
        if extracted is None:
            m_env_uses = re.match(
                r"^(?:(.+?)(?:'s)?\s+)?(production|prod|staging|stage|development|dev|testing|qa)\s+environment\s+(?:currently\s+)?(uses|use|used|runs|run|ran)\s+(.+)$",
                cleaned_no_hedge,
                flags=re.IGNORECASE,
            )
            if m_env_uses:
                subj_raw = (m_env_uses.group(1) or "its").strip()
                if subj_raw.lower() in {"its", "their", "the", "our", "it"}:
                    subj_raw = "it"
                env_ent = _resolve_anaphoric_subject(subj_raw, active_subject)
                env_raw = m_env_uses.group(2).lower()
                env_map = {
                    "prod": "production",
                    "production": "production",
                    "stage": "staging",
                    "staging": "staging",
                    "dev": "development",
                    "development": "development",
                    "qa": "testing",
                    "testing": "testing",
                }
                env_ctx = env_map.get(env_raw, "general")
                verb_used = m_env_uses.group(3).lower()
                raw_val = _clean_value_trailing_clauses(m_env_uses.group(4))
                raw_val_clean, attr_hint = _extract_version_value(raw_val)
                attr = attr_hint or _infer_attribute_from_value(raw_val)
                if env_ent and attr and raw_val_clean and env_ent.lower() not in _ANAPHORIC_SUBJECTS:
                    extracted = ExtractedFact(
                        entity=env_ent,
                        entity_type=infer_entity_type(env_ent, sent),
                        attribute=attr,
                        value=raw_val_clean,
                        context=env_ctx,
                        valid_from=valid_from,
                        valid_to=valid_to,
                        is_historical=is_historical or (verb_used in ("used", "ran") and not is_explicit_update),
                        is_explicit_update=is_explicit_update,
                        is_negation=is_negation,
                        is_uncertain=is_uncertain,
                        extraction_confidence=0.60 if is_uncertain else 0.89,
                        raw_clause=sent,
                    )

        # Pattern 5a: "<Entity> uses <Val> as (its|the|their) <AttrPhrase>"
        if extracted is None:
            m_uses_as = re.match(
                r"^(.+?)\s+(?:(?:currently|now|previously|formerly)\s+)?(uses|use|used)\s+(.+?)\s+as\s+(?:its|the|their)\s+(.+)$",
                cleaned_no_hedge,
                flags=re.IGNORECASE,
            )
            if m_uses_as:
                ent = _resolve_anaphoric_subject(m_uses_as.group(1), active_subject)
                verb_used = m_uses_as.group(2).lower()
                raw_val = _clean_value_trailing_clauses(m_uses_as.group(3))
                attr = normalize_attribute_name(_clean_value_trailing_clauses(m_uses_as.group(4)))
                is_past_verb = verb_used == "used" and not is_explicit_update
                if ent and attr and raw_val:
                    extracted = ExtractedFact(
                        entity=ent,
                        entity_type=infer_entity_type(ent, sent),
                        attribute=attr,
                        value=raw_val,
                        context=context,
                        valid_from=valid_from,
                        valid_to=valid_to,
                        is_historical=is_historical or is_past_verb,
                        is_explicit_update=is_explicit_update or (" now " in f" {lowered} "),
                        is_negation=is_negation,
                        is_uncertain=is_uncertain,
                        extraction_confidence=0.58 if is_uncertain else 0.90,
                        raw_clause=sent,
                    )

        # Pattern 5: "<Entity> (no longer)? uses/runs/has <Val>"
        if extracted is None:
            m_uses = re.match(
                r"^(.+?)\s+(?:(?:currently|now|previously|formerly|no longer)\s+)?(uses|use|used|runs|run|ran|has|have|had)\s+(.+)$",
                cleaned_no_hedge,
                flags=re.IGNORECASE,
            )
            if m_uses:
                ent = _resolve_anaphoric_subject(m_uses.group(1), active_subject)
                verb_used = m_uses.group(2).lower()
                raw_val = _clean_value_trailing_clauses(m_uses.group(3))
                # Handle "Python version 3.12"
                raw_val_clean, attr_hint = _extract_version_value(raw_val)
                attr = attr_hint or _infer_attribute_from_value(raw_val)
                is_past_verb = verb_used in ("used", "ran", "had") and not is_explicit_update
                extracted = ExtractedFact(
                    entity=ent,
                    entity_type=infer_entity_type(ent, sent),
                    attribute=attr,
                    value=raw_val_clean,
                    context=context,
                    valid_from=valid_from,
                    valid_to=valid_to,
                    is_historical=is_historical or is_past_verb,
                    is_explicit_update=is_explicit_update or (" now " in f" {lowered} "),
                    is_negation=is_negation,
                    is_uncertain=is_uncertain,
                    extraction_confidence=0.58 if is_uncertain else 0.88,
                    raw_clause=sent,
                )

        # Pattern 6: "<Entity>'s <Attribute> is/was <Val>"
        if extracted is None:
            m_poss = re.match(
                r"^(.+?)'s\s+(.+?)\s+(?:is|was|are)\s+(?:(not|no longer)\s+)?(.+)$",
                cleaned_no_hedge,
                flags=re.IGNORECASE,
            )
            if m_poss:
                ent = _resolve_anaphoric_subject(m_poss.group(1), active_subject)
                attr = normalize_attribute_name(m_poss.group(2))
                raw_val = _clean_value_trailing_clauses(m_poss.group(4))
                extracted = ExtractedFact(
                    entity=ent,
                    entity_type=infer_entity_type(ent, sent),
                    attribute=attr,
                    value=raw_val,
                    context=context,
                    valid_from=valid_from,
                    valid_to=valid_to,
                    is_historical=is_historical or (" was " in f" {cleaned_no_hedge.lower()} "),
                    is_explicit_update=is_explicit_update,
                    is_negation=is_negation or bool(m_poss.group(3)),
                    is_uncertain=is_uncertain,
                    extraction_confidence=0.58 if is_uncertain else 0.86,
                    raw_clause=sent,
                )

        # Pattern 6b (paragraph context): "(The|Its) <lowercase attribute> is/was <Val>"
        if extracted is None and active_subject:
            m_para_attr = re.match(
                r"^(?:[Tt]he|[Ii]ts)\s+([a-z][a-z0-9\s_-]{1,40})\s+(?:[Ii]s|[Ww]as|[Aa]re)\s+(?:(not|no longer)\s+)?(.+)$",
                cleaned_no_hedge,
            )
            if m_para_attr:
                attr = normalize_attribute_name(m_para_attr.group(1))
                raw_val = _clean_value_trailing_clauses(m_para_attr.group(3))
                if attr and raw_val:
                    extracted = ExtractedFact(
                        entity=active_subject,
                        entity_type=infer_entity_type(active_subject, sent),
                        attribute=attr,
                        value=raw_val,
                        context=context,
                        valid_from=valid_from,
                        valid_to=valid_to,
                        is_historical=is_historical or (" was " in f" {cleaned_no_hedge.lower()} "),
                        is_explicit_update=is_explicit_update,
                        is_negation=is_negation or bool(m_para_attr.group(2)),
                        is_uncertain=is_uncertain,
                        extraction_confidence=0.58 if is_uncertain else 0.86,
                        raw_clause=sent,
                    )

        # Pattern 6c: "<Val> is/was the <known attribute phrase> of/for <Entity>"
        if extracted is None:
            m_val_attr_of = re.match(
                r"^(.+?)\s+(?:is|was|are)\s+(?:the|a|an)\s+([a-z][a-z0-9\s_-]{1,45})\s+(?:of|for)\s+(.+)$",
                cleaned_no_hedge,
                flags=re.IGNORECASE,
            )
            if m_val_attr_of:
                attr_phrase_norm = normalize_snake_case(m_val_attr_of.group(2))
                spaced_attr = (attr_phrase_norm or "").replace("_", " ")
                if spaced_attr in ATTRIBUTE_SYNONYMS or attr_phrase_norm in ATTRIBUTE_SYNONYMS:
                    canon_attr = normalize_attribute_name(m_val_attr_of.group(2))
                    val_clean = _clean_value_trailing_clauses(m_val_attr_of.group(1))
                    ent_clean = _resolve_anaphoric_subject(_clean_value_trailing_clauses(m_val_attr_of.group(3)), active_subject)
                    if ent_clean and canon_attr and val_clean:
                        extracted = ExtractedFact(
                            entity=ent_clean,
                            entity_type=infer_entity_type(ent_clean, sent),
                            attribute=canon_attr,
                            value=val_clean,
                            context=context,
                            valid_from=valid_from,
                            valid_to=valid_to,
                            is_historical=is_historical or (" was " in f" {cleaned_no_hedge.lower()} "),
                            is_explicit_update=is_explicit_update,
                            is_negation=is_negation,
                            is_uncertain=is_uncertain,
                            extraction_confidence=0.58 if is_uncertain else 0.88,
                            raw_clause=sent,
                        )

        # Pattern 7: "<Entity> is/was <Status/Value>" e.g. "Server A is active"
        if extracted is None:
            m_is = re.match(
                r"^(.+?)\s+(?:is|was|are)\s+(?:(not|no longer)\s+)?(?:currently\s+)?(.+)$",
                cleaned_no_hedge,
                flags=re.IGNORECASE,
            )
            if m_is:
                ent = m_is.group(1).strip()
                raw_val = _clean_value_trailing_clauses(m_is.group(3))
                val_low = raw_val.lower()
                if val_low in ("active", "inactive", "online", "offline", "deprecated", "running", "stopped", "healthy", "down"):
                    attr = "status"
                elif m_is.group(2):
                    attr = "status"
                    raw_val = f"not {raw_val}"
                else:
                    attr = "description"
                extracted = ExtractedFact(
                    entity=ent,
                    entity_type=infer_entity_type(ent, sent),
                    attribute=attr,
                    value=raw_val,
                    context=context,
                    valid_from=valid_from,
                    valid_to=valid_to,
                    is_historical=is_historical or (" was " in f" {cleaned_no_hedge.lower()} "),
                    is_explicit_update=is_explicit_update,
                    is_negation=is_negation or bool(m_is.group(2)),
                    is_uncertain=is_uncertain,
                    extraction_confidence=0.55 if is_uncertain else 0.82,
                    raw_clause=sent,
                )

        # Fallback: Key-value "Entity: attr = val" (never invent arbitrary entity names for unparseable prose)
        if extracted is None:
            m_kv = re.match(r"^([^:]+):\s*([^=]+)=(.+)$", cleaned_no_hedge)
            if m_kv:
                ent = m_kv.group(1).strip()
                attr = normalize_attribute_name(m_kv.group(2))
                val = _clean_value_trailing_clauses(m_kv.group(3))
                if ent and attr and val:
                    extracted = ExtractedFact(
                        entity=ent,
                        entity_type=infer_entity_type(ent, sent),
                        attribute=attr,
                        value=val,
                        context=context,
                        valid_from=valid_from,
                        valid_to=valid_to,
                        is_historical=is_historical,
                        is_explicit_update=is_explicit_update,
                        is_negation=is_negation,
                        is_uncertain=is_uncertain,
                        extraction_confidence=0.80,
                        raw_clause=sent,
                    )

        if extracted is not None:
            facts.append(extracted)
            if extracted.entity.lower() not in _ANAPHORIC_SUBJECTS:
                active_subject = extracted.entity

    facts = normalize_relational_facts(facts, source_text=text)
    return ExtractionResult(facts=facts, extraction_method="rule_based")


# ---------------------------------------------------------------------------
# Gemini Provider
# ---------------------------------------------------------------------------
ALL_THINKING_LEVELS = frozenset({"minimal", "low", "medium", "high", "xhigh"})

MODEL_THINKING_LEVELS: Dict[str, frozenset[str]] = {
    "gemini-3.6-flash": frozenset({"minimal", "low", "medium", "high"}),
    "gemini-3.5-flash": frozenset({"minimal", "low", "medium", "high"}),
    "gemini-3.5-flash-lite": frozenset({"minimal", "low", "medium", "high"}),
    "gemini-3.1-flash-lite": frozenset({"minimal", "low", "medium", "high"}),
    "gemini-3-flash-preview": frozenset({"minimal", "low", "medium", "high"}),
    "gemini-3.8-flash": frozenset({"low", "medium", "high"}),
    "gemini-3.7-flash": frozenset({"low", "medium", "high"}),
    "gemini-3.1-pro-preview": frozenset({"low", "medium", "high"}),
    "gemini-3-pro-preview": frozenset({"low", "high"}),
    "gemini-2.5-flash": frozenset({"low", "medium", "high"}),
    "gemini-2.5-flash-lite": frozenset({"low", "medium", "high"}),
    "gemini-2.5-pro": frozenset({"low", "medium", "high"}),
    "gemini-4-carbon": frozenset({"low", "medium", "high"}),
    "gemini-4-argon": frozenset({"low", "medium", "high"}),
    "gemini-4-neon": frozenset({"low", "medium", "high", "xhigh"}),
    "gemini-4-hydrogen": frozenset({"low", "medium", "high", "xhigh"}),
}


def _normalize_model_id(model: str) -> str:
    cleaned = (model or "").strip().lower()
    if cleaned.startswith("models/"):
        cleaned = cleaned[len("models/"):]
    return cleaned


def get_supported_thinking_levels(model: str) -> frozenset[str]:
    norm = _normalize_model_id(model)
    if norm in MODEL_THINKING_LEVELS:
        return MODEL_THINKING_LEVELS[norm]
    if "flash-lite" in norm or "3.6-flash" in norm or "3.5-flash" in norm:
        return frozenset({"minimal", "low", "medium", "high"})
    if "4-neon" in norm or "4-hydrogen" in norm:
        return frozenset({"low", "medium", "high", "xhigh"})
    return frozenset({"low", "medium", "high"})


def resolve_thinking_level(model: str, thinking_level: Optional[str]) -> str:
    supported = get_supported_thinking_levels(model)
    if thinking_level is None or not str(thinking_level).strip():
        return "minimal" if "minimal" in supported else "low"
    level = str(thinking_level).strip().lower()
    if level not in ALL_THINKING_LEVELS:
        raise ValueError(
            f"Unsupported GEMINI_THINKING_LEVEL {level!r}. Must be one of {sorted(ALL_THINKING_LEVELS)}."
        )
    if level not in supported:
        raise ValueError(
            f"Thinking level {level!r} is not supported for model {model!r}. "
            f"Supported levels: {sorted(supported)}."
        )
    return level


class GeminiProvider(BaseReasoningProvider):
    """Uses Gemini Interactions API (google-genai) with Pydantic schema validation and deterministic fallback."""

    def __init__(
        self,
        api_key: str = "",
        model: str = "gemini-3.6-flash",
        thinking_level: Optional[str] = None,
        request_timeout_seconds: float = 10.0,
        cooldown_seconds: float = 60.0,
        query_budget_seconds: float = 24.0,
    ) -> None:
        self.api_key = (api_key or "").strip()
        self.model = (model or "gemini-3.6-flash").strip()
        self.thinking_level = resolve_thinking_level(self.model, thinking_level)
        self.request_timeout_seconds = max(0.5, float(request_timeout_seconds))
        self.cooldown_seconds = max(0.0, float(cooldown_seconds))
        self.query_budget_seconds = max(0.5, float(query_budget_seconds))
        self._cooldown_until: float = 0.0
        self._cooldown_reason: str = ""
        self._cooldown_lock = threading.Lock()
        self._budget_state = threading.local()
        self._client = None
        if self.api_key:
            try:
                from google import genai
                from google.genai import types

                timeout_ms = int(self.request_timeout_seconds * 1000)
                self._client = genai.Client(
                    api_key=self.api_key,
                    http_options=types.HttpOptions(
                        timeout=timeout_ms,
                        retry_options=types.HttpRetryOptions(attempts=1),
                    ),
                )
            except Exception as exc:
                logger.warning("Failed to initialize google-genai client; falling back to rule-based mode: %s", exc)
                self._client = None

    @contextmanager
    def query_budget(self, budget_seconds: Optional[float] = None) -> Iterator[None]:
        """Enforce a shared wall-clock Gemini budget across all stages of a single query."""
        budget = self.query_budget_seconds if budget_seconds is None else max(0.0, float(budget_seconds))
        prev_deadline = getattr(self._budget_state, "deadline", None)
        new_deadline = time.monotonic() + budget
        self._budget_state.deadline = min(prev_deadline, new_deadline) if prev_deadline is not None else new_deadline
        try:
            yield
        finally:
            self._budget_state.deadline = prev_deadline

    def _effective_call_timeout(self) -> Optional[float]:
        """Return bounded per-call timeout or None if the active query budget is exhausted."""
        deadline = getattr(self._budget_state, "deadline", None)
        if deadline is None:
            return self.request_timeout_seconds
        remaining = deadline - time.monotonic()
        if remaining <= 0.0:
            return None
        return min(self.request_timeout_seconds, remaining)

    def _generation_config(self) -> Dict[str, str]:
        return {"thinking_level": self.thinking_level}

    def _is_in_cooldown(self) -> bool:
        if self.cooldown_seconds <= 0:
            return False
        with self._cooldown_lock:
            return time.monotonic() < self._cooldown_until

    @staticmethod
    def _is_timeout_exception(exc: Exception) -> bool:
        if isinstance(exc, TimeoutError):
            return True
        if "timeout" in type(exc).__name__.lower():
            return True
        cause = getattr(exc, "__cause__", None)
        if isinstance(cause, Exception) and (
            isinstance(cause, TimeoutError) or "timeout" in type(cause).__name__.lower()
        ):
            return True
        return "timed out" in str(exc).lower()

    def _activate_cooldown(self, exc: Exception, budget_clamped: bool = False) -> bool:
        if isinstance(exc, (ValidationError, ValueError)) or self.cooldown_seconds <= 0:
            return False
        if budget_clamped and self._is_timeout_exception(exc):
            return False
        with self._cooldown_lock:
            self._cooldown_until = time.monotonic() + self.cooldown_seconds
            self._cooldown_reason = _sanitize_error_message(exc, self.api_key)
        return True

    @property
    def llm_enabled(self) -> bool:
        return self._client is not None

    def extract_facts(
        self,
        text: str,
        reference_date: Optional[str] = None,
    ) -> ExtractionResult:
        if not text or not text.strip():
            return ExtractionResult(facts=[], extraction_method="none")

        if self._client is not None and not self._is_in_cooldown():
            system_instruction = (
                "You are an information extraction engine for a temporal, conflict-aware memory system. "
                "Extract atomic structured facts strictly from the provided input text. "
                "Rules: "
                "1) Never invent facts, entities, attributes, or dates not explicitly stated in the text; return facts=[] for questions, greetings, or non-factual text. "
                "2) Split distinct facts into separate items in facts[]; never merge unrelated facts into one item, and NEVER split a single relational role statement into separate 'role' and target-entity items. "
                "3) Relational Role & Ownership Attribution: When a statement says a person or agent holds a role, leadership, ownership, or management relationship for a target entity (project, team, service, system, initiative, product, organization), ALWAYS set entity=<target entity>, attribute=<canonical role such as project_lead, team_lead, tech_lead, owner, manager, maintainer>, and value=<person or agent>—even when the sentence starts with the person's name (e.g. '<Person> is the lead of <Target>', '<Person> is the project lead of <Target>', '<Person> leads <Target>', '<Target> is led by <Person>', 'The lead of <Target> is <Person>' all become entity=<Target>, attribute=project_lead, value=<Person>). "
                "4) Resolve anaphoric references ('It', 'The project', 'The system') in multi-sentence passages to the primary entity established earlier in the passage. "
                "5) If no validity date is stated, set valid_from and valid_to to null. "
                "6) Infer concise canonical snake_case attribute names (e.g. primary_programming_language, python_version, database, backend_framework, frontend_framework, start_date, project_lead, team_lead, deployment_platform, deployment_region, employer, operating_system, status). Always use frontend_framework (not frontend) for frontend technologies. "
                "7) Capture context per fact (e.g. production, development, staging, consultant, full_time, or general). Default to 'general' unless a distinct situational, organizational, or operational environment context is explicitly stated. Never treat architectural component names like 'frontend' or leadership phrases like 'leads the development of' as context. "
                "8) Set is_explicit_update=true only if text states migration, upgrade, replacement, transition, or explicit correction. "
                "9) Set is_historical=true if the fact explicitly describes a past/former state. "
                "10) Set is_uncertain=true if text uses hedging (maybe, might, allegedly, unconfirmed). "
                f"Reference current date for resolving month-day dates without a year: {reference_date or 'current year'}."
            )
            for attempt in range(2):
                try:
                    interaction = self._client.interactions.create(
                        model=self.model,
                        input=f"Extract structured facts from:\n{text}",
                        system_instruction=system_instruction,
                        response_format={
                            "type": "text",
                            "mime_type": "application/json",
                            "schema": _ExtractedFactListSchema.model_json_schema(),
                        },
                        generation_config=self._generation_config(),
                        timeout=self.request_timeout_seconds,
                    )
                    raw_output = getattr(interaction, "output_text", None)
                    if not raw_output or not str(raw_output).strip():
                        raise ValueError("Empty structured extraction output from Gemini")

                    parsed = _ExtractedFactListSchema.model_validate_json(raw_output)
                    normalized_facts: List[ExtractedFact] = []
                    for fact in parsed.facts:
                        norm_attr = normalize_attribute_name(fact.attribute)
                        if not norm_attr:
                            raise ValueError("Empty attribute after normalization")
                        fact.attribute = norm_attr
                        clause_text = fact.raw_clause or (text if len(parsed.facts) == 1 else "")
                        fact.context = (
                            infer_context_from_text(
                                clause_text,
                                explicit_context=fact.context,
                                attribute=fact.attribute,
                            )
                            if clause_text
                            else (normalize_snake_case(fact.context) or "general")
                        )
                        normalized_facts.append(fact)
                    normalized_facts = normalize_relational_facts(normalized_facts, source_text=text)
                    return ExtractionResult(facts=normalized_facts, extraction_method=f"gemini:{self.model}")
                except (ValidationError, ValueError, Exception) as exc:
                    logger.warning(
                        "Gemini fact extraction attempt %d failed (%s)",
                        attempt + 1,
                        _sanitize_error_message(exc, self.api_key),
                    )
                    if self._activate_cooldown(exc):
                        break

            fallback_res = extract_facts_deterministic(text, reference_date=reference_date)
            return ExtractionResult(facts=fallback_res.facts, extraction_method="deterministic_fallback")

        if self._client is not None and self._is_in_cooldown():
            fallback_res = extract_facts_deterministic(text, reference_date=reference_date)
            return ExtractionResult(facts=fallback_res.facts, extraction_method="deterministic_fallback")

        return extract_facts_deterministic(text, reference_date=reference_date)

    def analyze_ambiguous_conflict(
        self,
        new_fact: ExtractedFact,
        existing_memory: MemoryRecord,
        existing_source: Optional[SourceRecord] = None,
        new_source: Optional[SourceRecord] = None,
    ) -> Dict[str, Any]:
        if self._client is not None and not self._is_in_cooldown():
            prompt = (
                "Compare the existing memory and the new fact to determine their relationship.\n"
                f"Existing memory: entity={existing_memory.entity_name or existing_memory.entity_id}, "
                f"attribute={existing_memory.attribute}, value={existing_memory.value}, "
                f"context={existing_memory.context}, valid_from={existing_memory.valid_from}, "
                f"valid_to={existing_memory.valid_to}, source={existing_source.source_type if existing_source else 'unknown'}\n"
                f"New fact: entity={new_fact.entity}, attribute={new_fact.attribute}, value={new_fact.value}, "
                f"context={new_fact.context}, valid_from={new_fact.valid_from}, valid_to={new_fact.valid_to}, "
                f"is_explicit_update={new_fact.is_explicit_update}, is_historical={new_fact.is_historical}, "
                f"raw_clause={new_fact.raw_clause}\n"
                "Do not assume a later statement always replaces an older one."
            )
            try:
                interaction = self._client.interactions.create(
                    model=self.model,
                    input=prompt,
                    response_format={
                        "type": "text",
                        "mime_type": "application/json",
                        "schema": _ConflictAnalysisSchema.model_json_schema(),
                    },
                    generation_config=self._generation_config(),
                    timeout=self.request_timeout_seconds,
                )
                raw_output = getattr(interaction, "output_text", None)
                if raw_output:
                    res = _ConflictAnalysisSchema.model_validate_json(raw_output)
                    return res.model_dump()
            except Exception as exc:
                logger.warning(
                    "Gemini conflict analysis failed (%s); using deterministic logic.",
                    _sanitize_error_message(exc, self.api_key),
                )
                self._activate_cooldown(exc)

        # Deterministic conservative fallback for ambiguous cases: flag contradiction!
        if new_fact.context != existing_memory.context and "general" not in (new_fact.context, existing_memory.context):
            return {
                "relation": "CONTEXT_DIFFERENCE",
                "can_coexist": True,
                "reason": f"Different contexts ({existing_memory.context} vs {new_fact.context}) allow coexistence.",
            }
        return {
            "relation": "CONTRADICTION",
            "can_coexist": False,
            "reason": "Incompatible values for the same entity, attribute, and context without explicit update evidence.",
        }

    def parse_query(
        self,
        question: str,
        reference_date: Optional[str] = None,
    ) -> Dict[str, Any]:
        cleaned_question = (question or "").strip()
        if not cleaned_question:
            return self._parse_query_deterministic(cleaned_question, reference_date=reference_date)

        if self._client is not None and not self._is_in_cooldown():
            call_timeout = self._effective_call_timeout()
            if call_timeout is None:
                logger.warning("Gemini query time budget exhausted before parse_query; using deterministic parser.")
                return self._parse_query_deterministic(cleaned_question, reference_date=reference_date)
            budget_clamped = call_timeout < self.request_timeout_seconds

            system_instruction = (
                "You are a structured query understanding component for a temporal knowledge-memory engine. "
                "Analyze the user's question and extract:\n"
                "1) entity: The primary entity referenced (or null if none). If the question targets a named team or "
                "sub-unit phrased possessively (e.g. '<Parent>'s <scope> team'), preserve the full sub-unit phrase as entity "
                "(e.g. entity=\"<Parent>'s <scope> team\", attribute=\"team_lead\", context=null) rather than splitting it.\n"
                "2) attribute: Open-ended concise snake_case name of the requested attribute or relationship "
                "inferred directly from the question's semantics (preserve standard snake_case compatibility "
                "with stored attributes like python_version, deployment_region, operating_system, employer, location, status, project_lead, team_lead). "
                "Do NOT put temporal modifiers like original_, initial_, previous_, former_, or current_ into attribute; express those via intent.\n"
                "3) time_reference: Any explicit past/target date, month, year, or time range in the question (or null). "
                "Set time_reference to null when asking about the current/present state (NEVER use 'current', 'now', 'present', or 'today').\n"
                "4) context: Any explicit environment, role, or situational context (or null if general/unspecified).\n"
                "5) intent: Exactly one of current, historical, timeline, uncertain, or general.\n"
                "Use 'historical' when asking about past states or specific past dates/periods, 'timeline' when asking "
                "how or when something changed over time, 'uncertain' when asking about conflicts or unconfirmed facts, "
                "'current' when asking about present state, and 'general' otherwise."
            )
            prompt = f"Parse this memory query:\n{cleaned_question}"
            if reference_date:
                prompt += f"\nReference date: {reference_date}"

            try:
                interaction = self._client.interactions.create(
                    model=self.model,
                    input=prompt,
                    system_instruction=system_instruction,
                    response_format={
                        "type": "text",
                        "mime_type": "application/json",
                        "schema": _QueryIntentSchema.model_json_schema(),
                    },
                    generation_config=self._generation_config(),
                    timeout=call_timeout,
                )
                raw_output = getattr(interaction, "output_text", None)
                if not raw_output or not str(raw_output).strip():
                    raise ValueError("Empty structured output from Gemini query parser")

                validated = _QueryIntentSchema.model_validate_json(raw_output)
                parsed = validated.model_dump()
                raw_attr = parsed.get("attribute")
                parsed["attribute"] = normalize_query_attribute(raw_attr)

                raw_time_ref = parsed.get("time_reference")
                if is_current_time_reference(raw_time_ref):
                    parsed["time_reference"] = None
                    if parsed.get("intent") == "historical" and not re.search(
                        r"\b(?:did|was|were|used to|previously|formerly|earlier|original|originally|before|until|in the past|prior)\b",
                        cleaned_question.lower(),
                    ):
                        parsed["intent"] = "current"

                ctx = parsed.get("context")
                if ctx is not None:
                    norm_ctx = normalize_snake_case(ctx)
                    parsed["context"] = None if norm_ctx in (None, "general") else norm_ctx

                parsed = _align_possessive_subunit_query(cleaned_question, parsed)
                if (
                    parsed.get("attribute") == "start_date"
                    and parsed.get("intent") == "historical"
                    and not parsed.get("time_reference")
                ):
                    parsed["intent"] = "current"
                parsed["parsing_source"] = f"gemini:{self.model}"
                return parsed
            except (ValidationError, ValueError, Exception) as exc:
                logger.warning(
                    "Gemini query parsing failed (%s); falling back to deterministic parser.",
                    _sanitize_error_message(exc, self.api_key),
                )
                self._activate_cooldown(exc, budget_clamped=budget_clamped)

        return self._parse_query_deterministic(cleaned_question, reference_date=reference_date)

    @staticmethod
    def _parse_query_deterministic(question: str, reference_date: Optional[str] = None) -> Dict[str, Any]:
        q = (question or "").strip()
        lowered = q.lower()

        intent = "current"
        if any(w in lowered for w in ("uncertain", "disputed", "conflict", "contradict", "unconfirmed")):
            intent = "uncertain"
        elif any(w in lowered for w in ("history", "timeline", "evolve", "when did", "migrate", "changed")):
            intent = "timeline"
        elif (
            re.search(r"\b(?:did|was|were|previously|formerly|used to|in the past|earlier|original|originally|prior)\b", lowered)
            or re.search(
                r"\b(?:in|during|on)\s+(?:january|february|march|april|may|june|july|august|september|october|november|december|\d{4}-\d{2}-\d{2})\b",
                lowered,
            )
        ):
            intent = "historical"

        # Time reference extraction
        time_ref: Optional[str] = None
        dates = extract_date_mentions(q, reference_date=reference_date)
        if dates:
            time_ref = dates[0]
        else:
            m_month = re.search(
                r"\b(?:in|during)\s+(january|february|march|april|may|june|july|august|september|october|november|december)(?:\s+(\d{4}))?\b",
                lowered,
            )
            if m_month:
                time_ref = m_month.group(0).replace("in ", "").replace("during ", "").strip()

        context = infer_context_from_text(q)
        if context == "general":
            context = None

        attribute: Optional[str] = None
        # Mask out subunit entity phrases (e.g. "frontend team") so "frontend" in a team name
        # does not shadow role/count attributes like "leads" or "developer_count".
        attr_target_q = re.sub(
            r"\b(?:the\s+)?[a-z0-9_-]+\s+(?:team|squad|group|unit|division|department)\b",
            " ",
            lowered,
        )
        attr_search_text = re.sub(r"[\s_]+", " ", attr_target_q)
        query_synonyms = {
            **ATTRIBUTE_SYNONYMS,
            "leads": "project_lead",
            "leading": "project_lead",
            "led by": "project_lead",
            "lead of": "project_lead",
            "started": "start_date",
            "launched": "start_date",
            "founded": "start_date",
            "how many developers": "developer_count",
        }
        for phrase, norm in sorted(query_synonyms.items(), key=lambda x: len(x[0]), reverse=True):
            if re.search(rf"\b{re.escape(phrase)}\b", attr_search_text):
                attribute = norm
                break
        if attribute is None and any(w in lowered for w in ("deploy", "deployed", "region", "where")):
            attribute = "deployment_region"
        if attribute == "start_date" and intent == "historical" and not time_ref:
            intent = "current"

        # Entity heuristic: look for capitalized phrases or "Server X" / "production server"
        entity: Optional[str] = None
        m_server = re.search(r"\b((?:Server|Node|Machine|Cluster|Service|App)[-\s][A-Za-z0-9_-]+)\b", q, re.IGNORECASE)
        if m_server:
            entity = m_server.group(1).strip()
        else:
            # Look for proper nouns not at start-of-question words
            tokens = re.findall(r"\b[A-Z][a-zA-Z0-9_-]*\b", q)
            stop_caps = {"What", "When", "Where", "Who", "Which", "How", "Does", "Did", "Is", "Was", "Are", "Were", "Tell", "Show", "List", "In", "On", "At", "The", "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December", "Python"}
            filtered = [t for t in tokens if t not in stop_caps]
            if filtered:
                entity = " ".join(filtered[:2]) if len(filtered) >= 2 and f"{filtered[0]} {filtered[1]}" in q else filtered[0]
            else:
                m_sub = re.search(
                    r"\b(?:the\s+)?([a-z0-9_-]+\s+(?:team|squad|group|unit|division|department))\b",
                    lowered,
                )
                if m_sub:
                    entity = m_sub.group(1).strip()

        parsed = {
            "entity": entity,
            "attribute": attribute,
            "time_reference": time_ref,
            "context": context,
            "intent": intent,
            "parsing_source": "deterministic_fallback",
        }
        return _align_possessive_subunit_query(q, parsed)

    
    def generate_answer(
        self,
        question: str,
        memories: List[Dict[str, Any]],
        conflicts: List[Dict[str, Any]],
        query_intent: Dict[str, Any],
    ) -> str:
        res = self.generate_structured_answer(
            question=question,
            memories=memories,
            conflicts=conflicts,
            query_intent=query_intent,
        )
        return res["answer"]

    def generate_answer_with_method(
        self,
        question: str,
        memories: List[Dict[str, Any]],
        conflicts: List[Dict[str, Any]],
        query_intent: Dict[str, Any],
    ) -> tuple[str, str]:
        res = self.generate_structured_answer(
            question=question,
            memories=memories,
            conflicts=conflicts,
            query_intent=query_intent,
        )
        return res["answer"], res["generation_method"]

    def select_evidence(
        self,
        question: str,
        memories: List[Dict[str, Any]],
        conflicts: List[Dict[str, Any]],
        query_intent: Dict[str, Any],
        entity_resolver: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Stage 1: Evaluate answerability and propose candidate evidence memory IDs."""
        if not memories:
            return {
                "answer": (
                    "I could not find reliable stored memories matching your query. "
                    "Please verify the entity, context, or time range, or add new information first."
                ),
                "answerable": False,
                "evidence_memory_ids": [],
                "reasoning_summary": "No matching memories were retrieved.",
                "generation_method": "no_matching_memories",
            }

        if self._client is not None and not self._is_in_cooldown():
            call_timeout = self._effective_call_timeout()
            if call_timeout is None:
                logger.warning("Gemini query time budget exhausted before select_evidence; using deterministic fallback.")
            else:
                budget_clamped = call_timeout < self.request_timeout_seconds
                context_payload = {
                    "question": question,
                    "query_intent": query_intent,
                    "retrieved_memories": [
                        {
                            "memory_id": m["id"],
                            "entity": m.get("entity_name") or m.get("entity_id"),
                            "attribute": m["attribute"],
                            "value": m["value"],
                            "context": m["context"],
                            "status": m["status"],
                            "valid_from": m.get("valid_from"),
                            "valid_to": m.get("valid_to"),
                            "confidence": m.get("confidence_score"),
                            "source_name": m.get("source_name"),
                        }
                        for m in memories
                    ],
                    "conflicts": conflicts,
                }

                try:
                    interaction = self._client.interactions.create(
                        model=self.model,
                        input=(
                            "Evaluate answerability and select supporting evidence memory IDs "
                            f"using only the provided retrieved_memories:\n{context_payload}"
                        ),
                        system_instruction=(
                            "You are the evidence-selection component for MemoryMesh. "
                            "Evaluate ONLY the provided retrieved_memories. "
                            "Decide whether the supplied memories actually contain the requested attribute, "
                            "entity, context, and temporal state. "
                            "Do NOT invent missing attributes and do NOT treat entity similarity alone (same entity, "
                            "different attribute) as evidence that an attribute is known. "
                            "If the memories do not support an answer, set answerable=false and evidence_memory_ids=[]. "
                            "If supported, set answerable=true and list only the exact memory_id values that directly "
                            "support the answer in evidence_memory_ids."
                        ),
                        response_format={
                            "type": "text",
                            "mime_type": "application/json",
                            "schema": _AnswerSchema.model_json_schema(),
                        },
                        generation_config=self._generation_config(),
                        timeout=call_timeout,
                    )

                    raw_output = getattr(interaction, "output_text", None)
                    if not raw_output or not str(raw_output).strip():
                        raise ValueError("Empty structured evidence-selection output from Gemini")

                    parsed = _AnswerSchema.model_validate_json(raw_output)
                    return {
                        "answer": parsed.answer,
                        "answerable": parsed.answerable,
                        "evidence_memory_ids": parsed.evidence_memory_ids,
                        "reasoning_summary": parsed.reasoning_summary,
                        "generation_method": f"gemini:{self.model}",
                    }
                except (ValidationError, ValueError, Exception) as exc:
                    logger.warning(
                        "Gemini evidence selection failed (%s); using deterministic fallback.",
                        _sanitize_error_message(exc, self.api_key),
                    )
                    self._activate_cooldown(exc, budget_clamped=budget_clamped)

        from backend.core.answer_generator import filter_eligible_memories

        eligible_memories, _ = filter_eligible_memories(
            memories, query_intent, entity_resolver=entity_resolver, question=question
        )
        if not eligible_memories:
            return {
                "answer": "Insufficient evidence in stored memories to answer this question.",
                "answerable": False,
                "evidence_memory_ids": [],
                "reasoning_summary": (
                    "No retrieved memories satisfied entity, attribute, context, and temporal eligibility checks."
                ),
                "generation_method": "deterministic_fallback",
            }

        return {
            "answer": "",
            "answerable": True,
            "evidence_memory_ids": [str(m["id"]) for m in eligible_memories if m.get("id")],
            "reasoning_summary": "Selected eligible memories via deterministic fallback.",
            "generation_method": "deterministic_fallback",
        }

    def generate_grounded_answer(
        self,
        question: str,
        validated_memories: List[Dict[str, Any]],
        conflicts: List[Dict[str, Any]],
        query_intent: Dict[str, Any],
        allow_llm: bool = True,
    ) -> tuple[str, str]:
        """Stage 2: Generate the final answer strictly from Python-validated evidence memories."""
        if not validated_memories:
            raise ValueError("generate_grounded_answer requires non-empty validated_memories")

        if allow_llm and self._client is not None and not self._is_in_cooldown():
            call_timeout = self._effective_call_timeout()
            if call_timeout is None:
                logger.warning("Gemini query time budget exhausted before generate_grounded_answer; using deterministic fallback.")
            else:
                budget_clamped = call_timeout < self.request_timeout_seconds
                validated_payload = {
                    "question": question,
                    "query_intent": query_intent,
                    "validated_memories": [
                        {
                            "memory_id": m["id"],
                            "entity": m.get("entity_name") or m.get("entity_id"),
                            "attribute": m["attribute"],
                            "value": m["value"],
                            "context": m["context"],
                            "status": m["status"],
                            "valid_from": m.get("valid_from"),
                            "valid_to": m.get("valid_to"),
                            "confidence": m.get("confidence_score"),
                            "source_name": m.get("source_name"),
                        }
                        for m in validated_memories
                    ],
                    "conflicts": conflicts,
                }

                try:
                    interaction = self._client.interactions.create(
                        model=self.model,
                        input=(
                            "Generate the final answer strictly and exclusively using only "
                            f"the provided validated_memories:\n{validated_payload}"
                        ),
                        system_instruction=(
                            "You are the final answer generator for MemoryMesh. "
                            "Generate the answer ONLY from the provided validated_memories. "
                            "Clearly distinguish current vs historical facts, mention validity dates when present, "
                            "warn explicitly about any DISPUTED/UNCERTAIN status or unresolved conflicts, "
                            "and never introduce claims not present in validated_memories."
                        ),
                        response_format={
                            "type": "text",
                            "mime_type": "application/json",
                            "schema": _GroundedAnswerSchema.model_json_schema(),
                        },
                        generation_config=self._generation_config(),
                        timeout=call_timeout,
                    )

                    raw_output = getattr(interaction, "output_text", None)
                    if not raw_output or not str(raw_output).strip():
                        raise ValueError("Empty final answer output from Gemini")

                    parsed = _GroundedAnswerSchema.model_validate_json(raw_output)
                    return parsed.answer, f"gemini:{self.model}"
                except (ValidationError, ValueError, Exception) as exc:
                    logger.warning(
                        "Gemini final answer generation failed (%s); using deterministic fallback.",
                        _sanitize_error_message(exc, self.api_key),
                    )
                    self._activate_cooldown(exc, budget_clamped=budget_clamped)

        answer = self._generate_answer_deterministic(
            question, validated_memories, conflicts, query_intent
        )
        return answer, "deterministic_fallback"

    def generate_structured_answer(
        self,
        question: str,
        memories: List[Dict[str, Any]],
        conflicts: List[Dict[str, Any]],
        query_intent: Dict[str, Any],
        entity_resolver: Optional[Any] = None,
    ) -> Dict[str, Any]:
        selection = self.select_evidence(
            question=question,
            memories=memories,
            conflicts=conflicts,
            query_intent=query_intent,
            entity_resolver=entity_resolver,
        )
        if not selection["answerable"] or not selection["evidence_memory_ids"]:
            return {
                "answer": selection["answer"] or "Insufficient evidence in stored memories to answer this question.",
                "answerable": False,
                "evidence_memory_ids": [],
                "reasoning_summary": selection["reasoning_summary"],
                "generation_method": selection["generation_method"],
            }

        from backend.core.answer_generator import filter_eligible_memories

        by_id = {str(m["id"]): m for m in memories if m.get("id")}
        proposed = [by_id[eid] for eid in selection["evidence_memory_ids"] if eid in by_id]
        validated, _ = filter_eligible_memories(
            proposed, query_intent, entity_resolver=entity_resolver, question=question
        )
        if not validated:
            return {
                "answer": "Insufficient evidence in stored memories to answer this question.",
                "answerable": False,
                "evidence_memory_ids": [],
                "reasoning_summary": selection["reasoning_summary"],
                "generation_method": selection["generation_method"],
            }

        validated_ids = [str(m["id"]) for m in validated]
        validated_id_set = set(validated_ids)
        relevant_conflicts = [
            c
            for c in conflicts
            if c.get("memory_a_id") in validated_id_set
            or c.get("memory_b_id") in validated_id_set
            or not (c.get("memory_a_id") or c.get("memory_b_id"))
        ]
        allow_llm = selection["generation_method"] != "deterministic_fallback"
        final_answer, final_method = self.generate_grounded_answer(
            question=question,
            validated_memories=validated,
            conflicts=relevant_conflicts,
            query_intent=query_intent,
            allow_llm=allow_llm,
        )
        return {
            "answer": final_answer,
            "answerable": True,
            "evidence_memory_ids": validated_ids,
            "reasoning_summary": selection["reasoning_summary"],
            "generation_method": final_method,
        }


    @staticmethod
    def _generate_answer_deterministic(
        question: str,
        memories: List[Dict[str, Any]],
        conflicts: List[Dict[str, Any]],
        query_intent: Dict[str, Any],
    ) -> str:
        intent = query_intent.get("intent", "current")
        parts: List[str] = []

        if intent == "timeline":
            ordered = sorted(
                memories,
                key=lambda m: (m.get("valid_from") or m.get("observed_at") or ""),
            )
            lines = []
            for m in ordered:
                ent = m.get("entity_name") or m.get("entity_id")
                vf = m.get("valid_from") or "unspecified start"
                vt = m.get("valid_to") or "present"
                lines.append(
                    f"{ent} {m['attribute'].replace('_', ' ')} = {m['value']} "
                    f"[{vf} to {vt}] ({m['status']}, context: {m['context']})"
                )
            parts.append("Timeline from stored memories: " + "; ".join(lines) + ".")
        else:
            primary = memories[0]
            ent = primary.get("entity_name") or primary.get("entity_id")
            attr_label = primary["attribute"].replace("_", " ")

            if len(memories) == 1:
                m = primary
                if m["status"] == MemoryStatus.HISTORICAL.value:
                    validity_note = f" (valid from {m.get('valid_from') or 'unknown'} until {m.get('valid_to') or 'unknown'})"
                    parts.append(f"Historically, {ent}'s {attr_label} was {m['value']}{validity_note}.")
                elif m["status"] == MemoryStatus.DISPUTED.value:
                    parts.append(
                        f"Uncertain/Disputed: {ent}'s {attr_label} is reported as {m['value']}, "
                        "but there is an unresolved conflict in memory."
                    )
                elif m["status"] == MemoryStatus.UNCERTAIN.value:
                    parts.append(
                        f"Uncertain claim: {ent}'s {attr_label} may be {m['value']} "
                        f"(confidence {m.get('confidence_score', 0):.2f})."
                    )
                else:
                    vf_note = f" (valid from {m['valid_from']})" if m.get("valid_from") else ""
                    ctx_note = f" in {m['context']} context" if m.get("context") and m["context"] != "general" else ""
                    verb = "was" if intent == "historical" else "is currently"
                    parts.append(f"{ent}'s {attr_label} {verb} {m['value']}{ctx_note}{vf_note}.")
            else:
                disputed = [m for m in memories if m["status"] == MemoryStatus.DISPUTED.value]
                active = [m for m in memories if m["status"] == MemoryStatus.ACTIVE.value]
                historical = [m for m in memories if m["status"] == MemoryStatus.HISTORICAL.value]

                if disputed and not active:
                    vals = ", ".join(f"{m['value']} (source: {m.get('source_name', m['source_id'])})" for m in disputed)
                    parts.append(
                        f"There is an unresolved conflict regarding {ent}'s {attr_label}. "
                        f"Conflicting claims: {vals}."
                    )
                elif intent == "historical" and historical:
                    m = historical[0]
                    parts.append(
                        f"Historically, {ent}'s {attr_label} was {m['value']} "
                        f"(valid until {m.get('valid_to') or 'unknown'})."
                    )
                elif active:
                    descriptions = [
                        f"{m['value']} (context: {m['context']})" if m.get("context") != "general" else str(m["value"])
                        for m in active
                    ]
                    parts.append(f"For {ent}'s {attr_label}, active records show: {', '.join(descriptions)}.")
                else:
                    descriptions = [f"{m['value']} ({m['status']})" for m in memories[:3]]
                    parts.append(f"Matching records for {ent}'s {attr_label}: {', '.join(descriptions)}.")

        if conflicts:
            parts.append(
                f"Warning: {len(conflicts)} unresolved conflict(s) affect the retrieved facts."
            )

        return " ".join(parts)
