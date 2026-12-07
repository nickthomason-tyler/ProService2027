"""Spec models: the shared item fields, ten object kinds, change log entries and test results.

Field limits come from docs/epl-schema-notes.md; the query id that proved each one is cited next
to it. A spec item is one row of the configuration a client will get. Its `attributes` hold what
a catalog script will need as parameters.

References to other spec items are item ids. Names of objects that already exist in an EPL
environment go in fields ending `_existing`; Assess & Define checks those against the environment.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)

ID_PATTERN = r"^[a-z0-9][a-z0-9-]{0,63}$"
ItemId = Annotated[str, Field(pattern=ID_PATTERN)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Status(StrEnum):
    proposed = "proposed"
    confirmed = "confirmed"
    built = "built"
    validated = "validated"


class SourceType(StrEnum):
    document = "document"
    web = "web"
    person = "person"
    legacy = "legacy"
    epl = "epl"  # read from an environment through epl-read (Phase 9)


class Confidence(StrEnum):
    high = "high"
    medium = "medium"
    low = "low"


class Owner(StrEnum):
    tyler = "tyler"
    client = "client"


class Source(Strict):
    type: SourceType
    reference: str = Field(min_length=1, max_length=500)
    captured: date


# Evidence states from AssessDefine2026 and Process Discovery, shared by profile and spec items (D25, D34).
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


class SourceEvidence(Strict):
    """What the sources show about an item: the evidence state, the ledger sources and the reasoning."""

    state: EvidenceState
    refs: list[SourceId] = Field(default_factory=list)
    rationale: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _rules(self) -> SourceEvidence:
        if self.state == "Confirmed" and not self.refs:
            raise ValueError("a Confirmed item needs at least one source reference")
        if self.state == "Inferred" and not (self.rationale and self.refs):
            raise ValueError("an Inferred item needs a source reference and a rationale")
        if self.state == "Conflicting Sources" and len(set(self.refs)) < 2:
            raise ValueError("Conflicting Sources needs at least two source references, one for each side")
        return self


class FitGap(Strict):
    """How the item compares with what exists (design section 5): have, gap, need or tbd, and every departure
    from the baseline with the baseline value, the client value and the reason."""

    status: Literal["have", "gap", "need", "tbd"]
    baseline_ref: str | None = Field(default=None, max_length=200)
    baseline_value: Any = None
    client_value: Any = None
    reason: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _reasons(self) -> FitGap:
        if self.status == "gap" and not self.reason:
            raise ValueError("a gap needs its reason: what must change in the existing object")
        departs = self.baseline_value is not None and self.client_value is not None \
            and self.baseline_value != self.client_value
        if departs and not self.reason:
            raise ValueError("a departure from the baseline needs its reason")
        return self


class Confirmation(Strict):
    """Who confirmed the item, for which owner, when and how. Written only by a person."""

    by: str = Field(min_length=1, max_length=100)
    as_owner: Owner
    at: datetime
    via: Literal["cli", "review_import"]


class Reference(BaseModel):
    """A pointer from one item to another, used by validate_spec."""

    field: str
    target: str
    kinds: frozenset[str]


# --- kind attributes -------------------------------------------------------------------------

TemplateAction = Literal["new", "copy_existing", "reuse_existing"]

# WFACTIONTYPE names, proven by FU-4.
ActionType = Literal[
    "Receive Submittal", "Hold Meeting", "Hold Hearing", "Stop Workflow", "Generic Action", "Inspection",
    "Create Plan Case", "Create Sub Permit", "Violation", "Plan Activity", "Permit Activity", "Code Activity",
    "Create Report", "License Activity", "Task", "Professional License Activity", "Exam Request",
    "Exam Sitting", "Assess Fees", "Create Object Case", "Create Code Case", "Create Work Order",
    "Create Business License",
]
# Action types whose sub-record may be a spec item, and the kind it must be.
SUB_RECORD_KINDS: dict[str, str] = {
    "Inspection": "inspection_type",
    "Receive Submittal": "review_type",
    "Create Sub Permit": "permit_type",
}

# CACOMPUTATIONTYPE names, proven by FU-4.
FeeType = Literal["Calculated", "Percentage", "Fixed", "Adjustable", "Late Fee"]
# The CAMODULE names a library fee can apply to (proven in the sandbox, docs/epl-schema-notes.md).
FeeModule = Literal["Plan", "Permit", "Code Enforcement", "Cashier", "Business License", "Professional License",
                    "Rental Property Management", "Tax Remittance", "Application", "Inspection", "Impact Condition",
                    "Bond"]

# CUSTOMFIELDLAYOUTCONTROLTYPE controls that hold data, proven by FU-4, and the Label control (6, no data).
ControlType = Literal["Text Box", "Combo Box", "Check Box", "Hyperlink", "Worksheet", "Table", "Label"]

# CUSTOMFIELDTYPE names, proven by FU-4.
FieldType = Literal["Number", "Currency", "Date", "Whole Number", "Text", "Memo"]


class TemplateBase(Strict):
    action: TemplateAction = "new"
    copy_from_existing: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _copy_needs_a_source(self) -> TemplateBase:
        if self.action == "copy_existing" and not self.copy_from_existing:
            raise ValueError("action copy_existing needs copy_from_existing (the template to copy)")
        return self


class PermitTypeAttributes(Strict):
    name: str = Field(min_length=1, max_length=50)  # PMPERMITTYPE.NAME nvarchar(50), PT-1
    prefix: str = Field(min_length=1, max_length=20)  # PMPERMITTYPE.PERMITPREFIX nvarchar(20), PT-1
    description: str | None = None
    # Three-valued on purpose: None is "not stated", which the build fills (180 days, online), so it can be told from
    # "no expiry" (no_expiry) and from a stated 0 or false.
    days_until_expire: int | None = Field(default=None, ge=0)
    no_expiry: bool = False
    days_until_expire_from_last_inspection: int | None = Field(default=None, ge=0)
    available_online: bool | None = None
    online_apply_type: str | None = Field(default=None, max_length=50)
    contact_types: list[str] = Field(default_factory=list)
    required_licenses: list[str] = Field(default_factory=list)
    clone_from_existing: str | None = Field(default=None, max_length=50)
    role_security_like_existing: str | None = Field(default=None, max_length=50)
    # PMPERMITTYPE.DEFAULTPMPERMITSTATUSID and DEFAULTWEBPMPERMITSTATUSID reference PMPERMITSTATUS, PT-3.
    default_status_existing: str | None = Field(default=None, max_length=100)
    default_online_status_existing: str | None = Field(default=None, max_length=100)
    required_documents: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _no_expiry_has_no_days(self) -> PermitTypeAttributes:
        if self.no_expiry and self.days_until_expire is not None:
            raise ValueError("no_expiry and days_until_expire cannot both be stated")
        return self


class WorkClassAttributes(Strict):
    permit_type: ItemId
    name: str = Field(min_length=1, max_length=50)  # PMPERMITWORKCLASS.NAME nvarchar(50), PT-1
    workflow: ItemId  # PMPERMITTYPEWORKCLASS.WFTEMPLATEID is NOT NULL, PT-1
    fee_template: ItemId | None = None
    renewal_fee_template: ItemId | None = None
    custom_field_layout: ItemId | None = None
    online_custom_field_layout: ItemId | None = None
    allow_online: bool | None = None  # None is "not stated"; the build treats it as online
    # PMPERMITWORKCLASS.DESCRIPTION (nvarchar(max)): a concise narrative of the work class in industry language, drafted
    # by the agent and approved with the spec. Used only when the work class does not exist yet.
    description: str | None = Field(default=None, max_length=500)
    allow_review_online: str | None = Field(default=None, max_length=50)
    online_address_required: bool = False
    default_assigned_to: str | None = Field(default=None, max_length=100)


class WorkflowAction(Strict):
    order: int = Field(ge=1)
    name: str = Field(min_length=1, max_length=100)  # WFACTION.NAME nvarchar(100), WF-1
    action_type: ActionType
    sub_record: ItemId | None = None
    sub_record_existing: str | None = Field(default=None, max_length=100)
    sub_permit_work_class: ItemId | None = None  # the work class a Create Sub Permit action creates
    auto_fill: bool = False
    auto_receive: bool = False

    @model_validator(mode="after")
    def _sub_record_fits_the_action(self) -> WorkflowAction:
        if self.sub_permit_work_class and self.action_type != "Create Sub Permit":
            raise ValueError("sub_permit_work_class is only for a Create Sub Permit action")
        if self.sub_record and self.action_type not in SUB_RECORD_KINDS:
            allowed = ", ".join(SUB_RECORD_KINDS)
            raise ValueError(
                f"sub_record is only allowed on {allowed} actions; use sub_record_existing for "
                f"an existing object on a {self.action_type} action"
            )
        return self


class WorkflowStep(Strict):
    order: int = Field(ge=1)
    name: str = Field(min_length=1, max_length=100)  # WFSTEP.NAME nvarchar(100), WF-1
    actions: list[WorkflowAction] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_action_orders(self) -> WorkflowStep:
        orders = [a.order for a in self.actions]
        if len(orders) != len(set(orders)):
            raise ValueError(f"action order values must be unique within step {self.order}")
        return self


class WorkflowAttributes(TemplateBase):
    name: str = Field(min_length=1, max_length=50)  # WFTEMPLATE.NAME nvarchar(50), WF-1
    steps: list[WorkflowStep] = Field(default_factory=list)

    @model_validator(mode="after")
    def _steps_are_ordered(self) -> WorkflowAttributes:
        orders = [s.order for s in self.steps]
        if len(orders) != len(set(orders)):
            raise ValueError("step order values must be unique")
        if self.action != "reuse_existing" and not self.steps:
            raise ValueError("a new or copied workflow needs at least one step")
        return self


class FeeTemplateAttributes(TemplateBase):
    name: str = Field(min_length=1, max_length=30)  # CAFEETEMPLATE.CAFEETEMPLATENAME nvarchar(30), FE-1


def _money(value: Any) -> Any:
    if isinstance(value, str):
        cleaned = value.strip().replace("$", "").replace(",", "").removesuffix("%").strip()
        try:
            return Decimal(cleaned)
        except InvalidOperation as exc:
            raise ValueError(f"not a number: {value!r}") from exc
    return value


class FeeAttributes(Strict):
    fee_template: ItemId
    order: int = Field(ge=1)
    display_name: str = Field(min_length=1, max_length=50)  # CAFEETEMPLATEFEE.FEENAME nvarchar(50), FE-1
    library_fee_existing: str | None = Field(default=None, max_length=50)  # CAFEE.NAME nvarchar(50)
    # The CAFEE.NAME of a library fee to create for this item (library-fee-create). Names are what the template fee
    # finds its library fee by, so the name must be unique; the display name is the template fee's, and can repeat.
    library_fee_name: str | None = Field(default=None, min_length=1, max_length=50)
    fee_type: FeeType
    rate: Decimal | None = Field(default=None, ge=0)  # CAFEESETUP.AMOUNT money, FE-1; None only while TBD
    per_n_units: Decimal | None = Field(default=None, gt=0)
    minimum: Decimal | None = Field(default=None, ge=0)
    maximum: Decimal | None = Field(default=None, ge=0)
    input: str | None = Field(default=None, max_length=100)
    charge_when: str | None = Field(default=None, max_length=500)
    gl_debit: str | None = Field(default=None, max_length=50)
    gl_credit: str | None = Field(default=None, max_length=50)
    effective_date: date | None = None  # None only while TBD (validate_spec: required_values)
    hidden: bool = False
    online: bool = True
    # The modules a new library fee applies to (library-fee-create). A fee is normally available for the module the
    # process is configured against; an inspection fee for the parent record's module and Inspection.
    modules: list[FeeModule] = Field(default_factory=lambda: ["Permit"], min_length=1)

    @field_validator("modules")
    @classmethod
    def _modules_once(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("modules lists a module twice")
        return value

    _parse_money = field_validator("rate", "per_n_units", "minimum", "maximum", mode="before")(
        classmethod(lambda cls, v: _money(v))
    )

    @model_validator(mode="after")
    def _one_library_fee(self) -> FeeAttributes:
        if self.library_fee_existing and self.library_fee_name:
            raise ValueError("library_fee_existing and library_fee_name are both set; name the existing library fee "
                             "or the new one, not both")
        return self


class CustomFieldLayoutAttributes(TemplateBase):
    name: str = Field(min_length=1, max_length=50)  # CUSTOMFIELDLAYOUT.SNAME varchar(50), CF-1


class CustomFieldAttributes(Strict):
    layout: ItemId
    tab: str | None = Field(default=None, max_length=50)
    label: str = Field(min_length=1, max_length=50)  # CUSTOMFIELDOBJECT.SLABEL nvarchar(50), CF-1
    # CUSTOMFIELD.SFIELDNAME nvarchar(50), CF-1. Blank means the label without spaces.
    database_name: str | None = Field(default=None, pattern=r"^[A-Za-z][A-Za-z0-9]{0,49}$")
    control_type: ControlType
    field_type: FieldType | None = None
    required: bool = False
    pick_list: ItemId | None = None
    pick_list_existing: str | None = Field(default=None, max_length=50)
    default_value: str | None = None
    field_tip: str | None = None
    show_online: bool = False
    feeds_fee: bool = False

    @model_validator(mode="after")
    def _control_rules(self) -> CustomFieldAttributes:
        if self.control_type == "Combo Box" and not (self.pick_list or self.pick_list_existing):
            raise ValueError("a Combo Box field needs a pick list: pick_list or pick_list_existing")
        if self.control_type != "Combo Box" and (self.pick_list or self.pick_list_existing):
            raise ValueError("only a Combo Box field takes a pick list")
        if self.field_type and self.control_type != "Text Box":
            raise ValueError("field_type applies to Text Box fields only")
        if self.control_type == "Label" and (self.required or self.feeds_fee or self.default_value):
            raise ValueError("a Label control holds no data: it cannot be required, feed a fee or have a default")
        return self


class PickListValue(Strict):
    value: str = Field(min_length=1, max_length=50)  # CUSTOMFIELDPICKLISTITEM.SVALUE varchar(50), CF-1
    order: int = Field(ge=1)


class PickListAttributes(Strict):
    name: str = Field(min_length=1, max_length=50)
    values: list[PickListValue] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_values(self) -> PickListAttributes:
        values = [v.value.casefold() for v in self.values]
        orders = [v.order for v in self.values]
        if len(values) != len(set(values)):
            raise ValueError("pick list values must be unique")
        if len(orders) != len(set(orders)):
            raise ValueError("pick list order values must be unique")
        return self


class InspectionTypeAttributes(Strict):
    name: str = Field(min_length=1, max_length=50)  # IMINSPECTIONTYPE.NAME nvarchar(50), IN-1
    description: str | None = None
    department: str | None = Field(default=None, max_length=100)
    inspection_group: str | None = Field(default=None, max_length=100)  # the department's name when not stated


class ItemReview(Strict):
    name: str = Field(min_length=1, max_length=100)  # PLITEMREVIEWTYPE.NAME nvarchar(100), RV-1
    auto_add: bool = False
    # An item review type that does not exist yet is created with the review type (new). It needs its department; the
    # days until due default to 0 and its default status is In Review, as the item review types in the sandbox have.
    new: bool = False
    department: str | None = Field(default=None, min_length=1, max_length=100)
    days_until_due: int | None = Field(default=None, ge=0, le=9999)

    @model_validator(mode="after")
    def _new_item_review(self) -> ItemReview:
        if self.new and not self.department:
            raise ValueError("a new item review type needs its department")
        if not self.new and (self.department or self.days_until_due is not None):
            raise ValueError("department and days_until_due are for a new item review type; set new to true")
        return self


class ReviewTypeAttributes(Strict):
    name: str = Field(min_length=1, max_length=50)  # PLSUBMITTALTYPE.TYPENAME nvarchar(50), RV-1
    description: str | None = None
    # PLSUBMITTALTYPE.DAYSUNTILDUE int, nullable, and the same days on its workflow action. None means not stated.
    days_until_due: int | None = Field(default=None, ge=0, le=9999)
    item_reviews: list[ItemReview] = Field(default_factory=list)


class DecisionAttributes(Strict):
    """One open question or decision for the A&D workshops (design section 4). Only a person answers or
    defers it, through the epl command line; until then it blocks the items it names."""

    question: str = Field(min_length=1, max_length=1000)
    decision_kind: Literal["gap", "conflict", "missing_value", "departure", "design_choice"]
    party: Literal["client", "tyler", "joint"]
    department: str | None = Field(default=None, max_length=200)
    blocks: list[ItemId] = Field(default_factory=list)
    raised_from: list[str] = Field(default_factory=list)  # profile item ids, from the frozen profile
    proposed: str | None = Field(default=None, max_length=2000)
    state: Literal["open", "answered", "deferred"] = "open"
    answer: str | None = Field(default=None, max_length=2000)
    defer_reason: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _state(self) -> DecisionAttributes:
        if self.state == "answered" and not self.answer:
            raise ValueError("an answered decision needs its answer")
        if self.state == "deferred" and not self.defer_reason:
            raise ValueError("a deferred decision needs its defer_reason")
        if self.state == "open" and (self.answer or self.defer_reason):
            raise ValueError("an open decision has no answer or defer_reason yet")
        return self


# --- items -----------------------------------------------------------------------------------

class ItemBase(Strict):
    id: ItemId
    status: Status = Status.proposed
    source: Source
    confidence: Confidence
    owner: Owner
    process: str = Field(min_length=1, max_length=100)
    depends_on: list[ItemId] = Field(default_factory=list)
    version: int = Field(default=1, ge=1)
    confirmation: Confirmation | None = None
    # Phase 9 traceability (D34): what the sources show, the profile items the item came from, how it compares
    # with what exists, the consultant's notes, and the fields whose values the sources do not give yet.
    evidence: SourceEvidence | None = None
    derived_from: list[ItemId] = Field(default_factory=list)
    fit_gap: FitGap | None = None
    notes: str | None = Field(default=None, max_length=2000)
    tbd: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _confidence_follows_evidence(self) -> ItemBase:
        if self.evidence is not None and self.confidence != CONFIDENCE_FOR[self.evidence.state]:
            expected = CONFIDENCE_FOR[self.evidence.state].value
            raise ValueError(f"confidence: must be {expected} for {self.evidence.state} evidence, not "
                             f"{self.confidence.value}")
        return self

    def references(self) -> list[Reference]:
        return []

    def display_name(self) -> str:
        return getattr(getattr(self, "attributes", None), "name", "") or self.id


def _ref(field: str, target: str | None, *kinds: str) -> list[Reference]:
    return [Reference(field=field, target=target, kinds=frozenset(kinds))] if target else []


class PermitTypeItem(ItemBase):
    kind: Literal["permit_type"]
    attributes: PermitTypeAttributes


class WorkClassItem(ItemBase):
    kind: Literal["work_class"]
    attributes: WorkClassAttributes

    def references(self) -> list[Reference]:
        a = self.attributes
        return [
            *_ref("attributes.permit_type", a.permit_type, "permit_type"),
            *_ref("attributes.workflow", a.workflow, "workflow"),
            *_ref("attributes.fee_template", a.fee_template, "fee_template"),
            *_ref("attributes.renewal_fee_template", a.renewal_fee_template, "fee_template"),
            *_ref("attributes.custom_field_layout", a.custom_field_layout, "custom_field_layout"),
            *_ref("attributes.online_custom_field_layout", a.online_custom_field_layout, "custom_field_layout"),
        ]


class WorkflowItem(ItemBase):
    kind: Literal["workflow"]
    attributes: WorkflowAttributes

    def references(self) -> list[Reference]:
        refs: list[Reference] = []
        for step in self.attributes.steps:
            for action in step.actions:
                kind = SUB_RECORD_KINDS.get(action.action_type)
                if kind:
                    field = f"attributes.steps[{step.order}].actions[{action.order}].sub_record"
                    refs += _ref(field, action.sub_record, kind)
                field = f"attributes.steps[{step.order}].actions[{action.order}].sub_permit_work_class"
                refs += _ref(field, action.sub_permit_work_class, "work_class")
        return refs


class FeeTemplateItem(ItemBase):
    kind: Literal["fee_template"]
    attributes: FeeTemplateAttributes


class FeeItem(ItemBase):
    kind: Literal["fee"]
    attributes: FeeAttributes

    def references(self) -> list[Reference]:
        return _ref("attributes.fee_template", self.attributes.fee_template, "fee_template")

    def display_name(self) -> str:
        return self.attributes.display_name


class CustomFieldLayoutItem(ItemBase):
    kind: Literal["custom_field_layout"]
    attributes: CustomFieldLayoutAttributes


class CustomFieldItem(ItemBase):
    kind: Literal["custom_field"]
    attributes: CustomFieldAttributes

    def references(self) -> list[Reference]:
        a = self.attributes
        return [
            *_ref("attributes.layout", a.layout, "custom_field_layout"),
            *_ref("attributes.pick_list", a.pick_list, "pick_list"),
        ]

    def display_name(self) -> str:
        return self.attributes.label


class PickListItem(ItemBase):
    kind: Literal["pick_list"]
    attributes: PickListAttributes


class InspectionTypeItem(ItemBase):
    kind: Literal["inspection_type"]
    attributes: InspectionTypeAttributes


class ReviewTypeItem(ItemBase):
    kind: Literal["review_type"]
    attributes: ReviewTypeAttributes


CONFIGURATION_KINDS = frozenset({
    "permit_type", "work_class", "workflow", "fee_template", "fee", "custom_field_layout", "custom_field",
    "pick_list", "inspection_type", "review_type",
})


class DecisionItem(ItemBase):
    kind: Literal["decision"]
    attributes: DecisionAttributes

    def references(self) -> list[Reference]:
        return [Reference(field="attributes.blocks", target=target, kinds=CONFIGURATION_KINDS)
                for target in self.attributes.blocks]

    def display_name(self) -> str:
        return self.attributes.question[:80]


ITEM_CLASSES = (
    PermitTypeItem, WorkClassItem, WorkflowItem, FeeTemplateItem, FeeItem, CustomFieldLayoutItem,
    CustomFieldItem, PickListItem, InspectionTypeItem, ReviewTypeItem, DecisionItem,
)
KINDS: tuple[str, ...] = tuple(c.model_fields["kind"].annotation.__args__[0] for c in ITEM_CLASSES)

SpecItem = Annotated[
    PermitTypeItem | WorkClassItem | WorkflowItem | FeeTemplateItem | FeeItem | CustomFieldLayoutItem
    | CustomFieldItem | PickListItem | InspectionTypeItem | ReviewTypeItem | DecisionItem,
    Field(discriminator="kind"),
]
_SPEC_ITEM: TypeAdapter[Any] = TypeAdapter(SpecItem)


# --- change log entries and test results -----------------------------------------------------

class ChangeLogEntry(Strict):
    change_set_id: str = Field(min_length=1, max_length=100)
    spec_item_id: ItemId
    spec_version: int = Field(ge=1)
    tool: str = Field(min_length=1, max_length=100)
    script_id: str | None = None
    script_version: str | None = None
    parameters: dict[str, Any]
    environment: str = Field(min_length=1, max_length=100)
    before_snapshot: dict[str, Any]
    after_snapshot: dict[str, Any]
    rows_expected: int = Field(ge=0)
    rows_changed: int = Field(ge=0)
    timestamp: datetime
    agent_role: Literal["configuration"]


class Evidence(Strict):
    kind: Literal["query", "screenshot"]
    reference: str = Field(min_length=1, max_length=500)


class TestResult(Strict):
    __test__ = False  # not a pytest test class

    spec_item_id: ItemId
    spec_version: int = Field(ge=1)
    check: Literal["state", "e2e"]
    expected: Any
    observed: Any
    passed: bool
    evidence: list[Evidence]
    attempt: int = Field(ge=1)
    timestamp: datetime


# --- parsing with field-level messages -------------------------------------------------------

class FieldError(BaseModel):
    field: str
    message: str


class SpecValidationError(ValueError):
    def __init__(self, errors: list[FieldError]) -> None:
        self.errors = errors
        super().__init__("; ".join(f"{e.field}: {e.message}" for e in errors))


def _field_path(loc: tuple[Any, ...], strip_tag: bool, kinds: tuple[str, ...] = ()) -> str:
    parts = list(loc[1:] if strip_tag and loc and loc[0] in (kinds or KINDS) else loc)
    path = ""
    for part in parts:
        if isinstance(part, int):
            path += f"[{part}]"
        else:
            path += ("." if path else "") + str(part)
    return path


def _errors_from(exc: ValidationError, strip_tag: bool, kinds: tuple[str, ...] = ()) -> list[FieldError]:
    out = []
    for err in exc.errors():
        field = _field_path(tuple(err["loc"]), strip_tag, kinds)
        if err["type"] == "union_tag_invalid":
            field = "kind"
            message = f"unknown kind; expected one of: {', '.join(kinds or KINDS)}"
        elif err["type"] == "union_tag_not_found":
            field = "kind"
            message = "kind is required"
        else:
            message = re.sub(r"^Value error, ", "", err["msg"])
        out.append(FieldError(field=field or "item", message=message))
    return out


def parse_item(data: dict[str, Any]) -> Any:
    """Parse one spec item, raising SpecValidationError with one message per bad field."""
    try:
        return _SPEC_ITEM.validate_python(data)
    except ValidationError as exc:
        raise SpecValidationError(_errors_from(exc, strip_tag=True)) from exc


def parse_change_entry(data: dict[str, Any]) -> ChangeLogEntry:
    try:
        return ChangeLogEntry.model_validate(data)
    except ValidationError as exc:
        raise SpecValidationError(_errors_from(exc, strip_tag=False)) from exc


def parse_test_result(data: dict[str, Any]) -> TestResult:
    try:
        return TestResult.model_validate(data)
    except ValidationError as exc:
        raise SpecValidationError(_errors_from(exc, strip_tag=False)) from exc


def content_of(item: Any) -> dict[str, Any]:
    """The item as JSON, without lifecycle fields (status, confirmation, version)."""
    data = item.model_dump(mode="json")
    for key in ("status", "confirmation", "version"):
        data.pop(key, None)
    return data
