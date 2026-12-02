"""Client profile items (Phase 8, docs/design/epl-discovery.md section 3).

The profile is the second collection in a client record, written by Intake and confirmed by the
owner of each item. Every item carries an evidence state from AssessDefine2026 and Process
Discovery, and its confidence follows from that state. Evidence says what the sources show;
status `confirmed` means a person signed off.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, TypeAdapter, ValidationError, model_validator

from .models import (
    Confidence,
    FieldError,
    ItemBase,
    ItemId,
    Reference,
    SpecValidationError,
    Strict,
    _errors_from,
)

_CATALOG_PATH = Path(__file__).resolve().parents[3] / "data" / "module_catalog.json"
_CATALOG = json.loads(_CATALOG_PATH.read_text(encoding="utf-8"))
CORE_MODULES: tuple[str, ...] = tuple(m["id"] for m in _CATALOG["core_modules"])
SHARED_DOMAINS: tuple[str, ...] = tuple(m["id"] for m in _CATALOG["shared_domains"])
CATALOG_DOMAINS: tuple[tuple[str, str], ...] = tuple(
    [(m, "core_module") for m in CORE_MODULES] + [(d, "shared_domain") for d in SHARED_DOMAINS]
)

EvidenceState = Literal[
    "Confirmed", "Inferred", "Not Explicitly Stated", "Conflicting Sources", "Needs Client Validation"
]
CONFIDENCE_FOR: dict[str, Confidence] = {
    "Confirmed": Confidence.high,
    "Inferred": Confidence.medium,
    "Not Explicitly Stated": Confidence.low,
    "Conflicting Sources": Confidence.low,
    "Needs Client Validation": Confidence.low,
}
SourceId = Annotated[str, Field(pattern=r"^SRC-\d{3,}$")]

# Process Discovery's municipal families, kept for client-facing roll-ups (D25).
Family = Literal[
    "Building Permits",
    "Trade Permits",
    "Planning and Zoning",
    "Engineering and Public Works",
    "Right-of-Way",
    "Fire Prevention and Fire Review",
    "Business Licensing",
    "Code Enforcement",
    "Inspections and Plan Review",
    "Service Requests and Operational Cases",
    "Other",
]

# AssessDefine2026 process collections that hold findings, with the columns each may carry.
TOPIC_COLUMNS: dict[str, tuple[str, ...]] = {
    "case_types": ("name", "classification", "description", "status", "notes"),
    "requirements": ("name", "category", "requirement", "timing", "notes"),
    "contacts": ("role", "required", "validation", "owner_system", "notes"),
    "reviews": ("name", "department", "trigger", "outcome", "notes"),
    "inspections": ("name", "department", "trigger", "outcomes", "notes"),
    "documents": ("name", "type", "generation_point", "delivery", "notes"),
    "workflow_steps": ("order", "name", "owner", "entry_criteria", "exit_criteria", "status", "notes"),
    "fees": ("name", "amount", "calculation", "trigger", "due", "accounting", "notes"),
    "fields": ("name", "group", "data_type", "requirement", "values", "notes"),
    "automations": ("name", "trigger", "action", "conditions", "notes"),
    "online_settings": ("area", "decision", "visibility", "notes"),
    "integrations": ("name", "direction", "system", "data", "notes"),
}
Topic = Literal[
    "case_types",
    "requirements",
    "contacts",
    "reviews",
    "inspections",
    "documents",
    "workflow_steps",
    "fees",
    "fields",
    "automations",
    "online_settings",
    "integrations",
]
Module = Literal[CORE_MODULES]  # type: ignore[valid-type]
Domain = Literal[CORE_MODULES + SHARED_DOMAINS]  # type: ignore[valid-type]


class Evidence(Strict):
    state: EvidenceState
    refs: list[SourceId] = Field(default_factory=list)
    rationale: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _rules(self) -> Evidence:
        if self.state == "Confirmed" and not self.refs:
            raise ValueError("a Confirmed item needs at least one source reference")
        if self.state == "Inferred" and not (self.rationale and self.refs):
            raise ValueError("an Inferred item needs a source reference and a rationale")
        if self.state == "Conflicting Sources" and len(set(self.refs)) < 2:
            raise ValueError("Conflicting Sources needs at least two source references, one for each side")
        return self


class ProfileItemBase(ItemBase):
    evidence: Evidence
    confidence: Confidence | None = None  # derived from evidence.state

    @model_validator(mode="after")
    def _confidence_follows_evidence(self) -> ProfileItemBase:
        derived = CONFIDENCE_FOR[self.evidence.state]
        if self.confidence is None:
            object.__setattr__(self, "confidence", derived)
        elif self.confidence != derived:
            raise ValueError(
                f"confidence: must be {derived.value} for {self.evidence.state} evidence, not {self.confidence.value}"
            )
        return self

    def display_name(self) -> str:
        a = getattr(self, "attributes", None)
        return getattr(a, "name", None) or getattr(a, "question", None) or getattr(a, "domain", None) or self.id


# --- kinds -----------------------------------------------------------------------------------


class JurisdictionAttributes(Strict):
    name: str = Field(min_length=1, max_length=200)
    state: str = Field(min_length=1, max_length=50)  # US state, Canadian province or territory
    jurisdiction_type: str = Field(min_length=1, max_length=50)
    base_url: str = Field(pattern=r"^https?://\S+$")
    official_domains: list[Annotated[str, Field(pattern=r"^[a-z0-9.-]+\.[a-z]{2,}$")]] = Field(min_length=1)
    # The client's own library on a code publisher's site, such as Municode (D32): an https path, never a
    # whole domain, so the crawl and saved pages are official there without reaching other jurisdictions.
    code_library_urls: list[Annotated[str, Field(pattern=r"^https://[a-z0-9.-]+\.[a-z]{2,}/[^\s/]\S*$")]] = Field(
        default_factory=list, max_length=10)
    known_departments: list[str] = Field(default_factory=list)


class ScopeItemAttributes(Strict):
    module: Domain
    in_scope: bool
    description: str = Field(min_length=1, max_length=500)
    quantity_or_limit: str | None = Field(default=None, max_length=200)
    contract_reference: str = Field(min_length=1, max_length=200)


class CoverageAttributes(Strict):
    domain: Domain
    domain_type: Literal["core_module", "shared_domain"]
    status: Literal["found", "not found", "not applicable", "needs manual follow-up"]
    website_checked: bool = False
    code_checked: bool = False
    fees_checked: bool = False
    forms_checked: bool = False
    notes: str | None = None

    @model_validator(mode="after")
    def _type_matches_catalog(self) -> CoverageAttributes:
        expected = "core_module" if self.domain in CORE_MODULES else "shared_domain"
        if self.domain_type != expected:
            raise ValueError(f"{self.domain} is a {expected} in the module catalog")
        return self


class ProcessAttributes(Strict):
    process_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")
    module: Module
    family: Family = "Other"
    name: str = Field(min_length=1, max_length=100)
    department: str | None = Field(default=None, max_length=200)
    purpose: str | None = Field(default=None, max_length=2000)
    scope_status: Literal["in_scope", "out_of_scope", "not_assessed"] = "not_assessed"


class FindingAttributes(Strict):
    process: ItemId
    topic: Topic
    name: str = Field(min_length=1, max_length=200)
    details: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _details_fit_the_topic(self) -> FindingAttributes:
        allowed = TOPIC_COLUMNS[self.topic]
        unknown = sorted(set(self.details) - set(allowed))
        if unknown:
            raise ValueError(f"details for {self.topic} may hold {', '.join(allowed)}; not {', '.join(unknown)}")
        return self


class OpenQuestionAttributes(Strict):
    question: str = Field(min_length=1, max_length=1000)
    rationale: str | None = Field(default=None, max_length=2000)
    priority: Literal["high", "medium", "low"] = "medium"
    blocks: list[ItemId] = Field(default_factory=list)


Scalar = str | int | float | bool | None


class LegacyProfileAttributes(Strict):
    """One legacy record type as the legacy system shows it (Phase 8b): what is configured, how much it was
    used, and the data quality issues the adapter found. Written by `legacy-read`, owned by the client."""

    system: Literal["cityview"]
    environment_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,62}$")
    record_type_code: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)
    catalog_status: Literal["Active", "Inactive", "Not in catalog"]
    permit_count: int = Field(ge=0)
    first_entered: str | None = None
    last_entered: str | None = None
    subtypes: list[dict[str, Scalar]] = Field(default_factory=list)
    work_classes: list[dict[str, Scalar]] = Field(default_factory=list)
    fees: list[dict[str, Scalar]] = Field(default_factory=list)
    inspections: list[dict[str, Scalar]] = Field(default_factory=list)
    fields_in_use: list[dict[str, Scalar]] = Field(default_factory=list)
    issues: list[dict[str, Scalar]] = Field(default_factory=list)


class JurisdictionItem(ProfileItemBase):
    kind: Literal["jurisdiction"]
    attributes: JurisdictionAttributes


class ScopeItem(ProfileItemBase):
    kind: Literal["scope_item"]
    attributes: ScopeItemAttributes

    def display_name(self) -> str:
        return f"{self.attributes.module}: {self.attributes.description}"


class CoverageItem(ProfileItemBase):
    kind: Literal["coverage"]
    attributes: CoverageAttributes


class ProcessItem(ProfileItemBase):
    kind: Literal["process"]
    attributes: ProcessAttributes


class FindingItem(ProfileItemBase):
    kind: Literal["finding"]
    attributes: FindingAttributes

    def references(self) -> list[Reference]:
        return [Reference(field="attributes.process", target=self.attributes.process, kinds=frozenset({"process"}))]


class OpenQuestionItem(ProfileItemBase):
    kind: Literal["open_question"]
    attributes: OpenQuestionAttributes

    def references(self) -> list[Reference]:
        return [
            Reference(field="attributes.blocks", target=target, kinds=frozenset(PROFILE_KINDS))
            for target in self.attributes.blocks
        ]


class LegacyProfileItem(ProfileItemBase):
    kind: Literal["legacy_profile"]
    attributes: LegacyProfileAttributes


PROFILE_CLASSES = (JurisdictionItem, ScopeItem, CoverageItem, ProcessItem, FindingItem, OpenQuestionItem,
                   LegacyProfileItem)
PROFILE_KINDS: tuple[str, ...] = tuple(c.model_fields["kind"].annotation.__args__[0] for c in PROFILE_CLASSES)

ProfileItem = Annotated[
    JurisdictionItem | ScopeItem | CoverageItem | ProcessItem | FindingItem | OpenQuestionItem | LegacyProfileItem,
    Field(discriminator="kind"),
]
_PROFILE_ITEM: TypeAdapter[Any] = TypeAdapter(ProfileItem)
_PREFIXED = re.compile(r"^([a-z_]+(?:\.[a-z_]+)*): (.*)$", re.S)


def parse_profile_item(data: dict[str, Any]) -> Any:
    """Parse one profile item, raising SpecValidationError with one message per bad field."""
    try:
        return _PROFILE_ITEM.validate_python(data)
    except ValidationError as exc:
        errors = []
        for err in _errors_from(exc, strip_tag=True, kinds=PROFILE_KINDS):
            match = _PREFIXED.match(err.message) if err.field == "item" else None
            errors.append(FieldError(field=match.group(1), message=match.group(2)) if match else err)
        raise SpecValidationError(errors) from exc
