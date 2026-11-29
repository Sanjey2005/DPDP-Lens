"""The facts contract: what each collector hands to the rule engine.

Conventions every collector must follow:
- ``None`` means "the collector could not tell". An empty list means "looked, found none".
- Every fact object carries at least one evidence reference; so does every source block.
- Cookie values are never stored. The models reject unknown fields, so a ``value`` key fails.
- A change to these models bumps ``FACTS_SCHEMA_VERSION``.
"""

from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

# 1.1: page and transport fields (1.6); 1.2: consent reject layer, cookies after
# reject, withdrawal (1.5); 1.3: site metadata, grievance response days, extra
# withdrawal steps (1.9); 1.4: notice claims of no tracking or sharing, data items
# listed, rights named (1.10).
FACTS_SCHEMA_VERSION = "1.4"


class Source(StrEnum):
    """Evidence sources. Each name is also the field that holds its facts in ``Facts``."""

    runtime = "runtime"
    consent = "consent"
    page = "page"
    transport = "transport"
    policy = "policy"
    apk = "apk"
    site = "site"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EvidenceRef(Strict):
    """Points at proof: a file in the evidence folder, optionally a request in it or a text span."""

    file: str
    request_id: str | None = None
    start: int | None = Field(default=None, ge=0)
    end: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _span(self):
        if (self.start is None) != (self.end is None):
            raise ValueError("start and end come together")
        if self.start is not None and self.start > self.end:
            raise ValueError("start is after end")
        return self


class Fact(Strict):
    evidence: list[EvidenceRef] = Field(min_length=1)


class SourceFacts(Fact):
    """A source block. Its own evidence is the base artifact (HAR, screenshot, saved page)."""


# --- runtime: first visit, before any consent action ---


class TrackerHit(Fact):
    host: str
    owner: str | None = None
    category: str | None = None


class Cookie(Fact):
    name: str
    domain: str
    secure: bool
    http_only: bool
    same_site: Literal["Strict", "Lax", "None"] | None = None
    owner: str | None = None
    category: str | None = None


class RuntimeFacts(SourceFacts):
    trackers_before_action: list[TrackerHit] | None = None
    tracking_cookies_before_action: list[Cookie] | None = None
    # Third parties that are not counted: known infrastructure, or "unclassified".
    other_third_parties: list[TrackerHit] | None = None


# --- consent: banner and the reject / accept visits ---


class Banner(Fact):
    vendor: str | None = None  # a known banner product (pinned Consent-O-Matic rules)
    has_accept: bool
    has_reject_first_layer: bool
    affirmative_action: (
        bool  # False for notice-only banners ("by continuing you agree")
    )
    # Layer on which the reject visit found "reject": 1, 2 (after "manage choices"), or
    # None when no reject was found or that visit could not run.
    reject_layer: int | None = None


class Withdrawal(Fact):
    """The control that stays after accepting, used to change or withdraw the choice (C3)."""

    text: str
    in_page: bool  # False: a link to another page, which the collector did not follow
    steps_to_withdraw: int | None = None  # clicks to reach "reject"; None = not counted
    steps_to_accept: int | None = None  # clicks it took to accept, for comparison
    # steps_to_withdraw - steps_to_accept; None if either is not known (C3 compares it)
    extra_steps: int | None = None


class ConsentFacts(SourceFacts):
    banner_found: bool | None = None
    banner: Banner | None = None
    trackers_after_reject: list[TrackerHit] | None = None
    tracking_cookies_after_reject: list[Cookie] | None = None  # newly set after reject
    trackers_after_accept: list[TrackerHit] | None = None
    withdrawal_found: bool | None = None
    withdrawal: Withdrawal | None = None


# --- page: site structure and forms ---


class Link(Fact):
    url: str
    text: str


class Form(Fact):
    """A form that asks for personal data or has a consent box. Read from the DOM only."""

    page_url: str
    # As written, query values dropped. "" = none written, or no <form> tag.
    action: str
    method: str = "get"  # "" for inputs outside any <form>
    # name, email, phone, aadhaar, pan, date_of_birth, address, password
    personal_fields: list[str]
    pre_ticked: list[str]  # labels of every box ticked before the visitor touched it
    pre_ticked_consent: list[str] = []  # those whose label records consent
    asks_consent: bool | None = None
    notice_link_nearby: bool | None = None  # in or next to the form, on its own page


class Contact(Fact):
    """A business contact for data questions published on a page other than the notice."""

    page_url: str
    quotes: list[str]


class Skipped(Fact):
    """A page the scan meant to read and could not: budget, robots, PDF, error."""

    url: str
    kind: str  # policy, signup, contact, login, indian_notice, http_probe
    reason: str


class PageFacts(SourceFacts):
    # Lists of findings are None, not [], when none was found but a page that could hold
    # one was not read.
    privacy_links: list[Link] | None = (
        None  # links from the home page to a privacy notice
    )
    notice_languages: list[str] | None = None  # "en", "hi", ... of the notice versions
    indian_notice_languages: list[str] | None = None  # the same without English
    data_contacts: list[Contact] | None = None
    forms: list[Form] | None = None
    consent_forms: list[Form] | None = None  # ask consent and ask for personal data
    consent_forms_without_notice: list[Form] | None = None
    preticked_consent_forms: list[Form] | None = None
    skipped: list[Skipped] | None = None


# --- transport ---


class TransportFacts(SourceFacts):
    https_enforced: bool | None = None
    hsts: bool | None = None  # None when no HTTPS reply was seen
    # Forms asking for personal data that are served or submitted over plain HTTP.
    insecure_form_posts: list[Form] | None = None
    # Every cookie seen on the pages read, with its flags.
    cookies: list[Cookie] | None = None


# --- policy: saved notice text; evidence spans are offsets into that text ---


class PolicyFinding(Fact):
    present: bool
    quotes: list[str] = []


class DataItem(Fact):
    """A kind of personal data the notice lists, in the forms' vocabulary (``Form.personal_fields``)."""

    kind: str


class NamedRight(Fact):
    """A right the notice's rights passages name: access, correction, erasure or nomination."""

    right: str


class PolicyFacts(SourceFacts):
    language: str | None = None
    personal_data: PolicyFinding | None = None
    purposes: PolicyFinding | None = None
    withdrawal: PolicyFinding | None = None
    rights: PolicyFinding | None = None
    board_complaint: PolicyFinding | None = None
    contact: PolicyFinding | None = None
    grievance: PolicyFinding | None = None
    children: PolicyFinding | None = None
    retention: PolicyFinding | None = None
    breach: PolicyFinding | None = None
    # The longest response period stated in the grievance passages, in days (N9).
    # None when no grievance finding states one.
    grievance_days: int | None = None
    # Unqualified statements that the site uses no trackers, or shares data with no one (X1).
    no_tracking_claim: PolicyFinding | None = None
    no_sharing_claim: PolicyFinding | None = None
    # Data kinds the notice lists (X2); [] = none listed; None = not English or no text.
    data_items: list[DataItem] | None = None
    # Rights named in the passages that explain rights (N5b); None as for data_items.
    rights_named: list[NamedRight] | None = None


# --- apk: placeholder until the Android add-on ---


class ApkFacts(SourceFacts):
    permissions: list[str] | None = None
    tracker_libraries: list[str] | None = None


# --- site: what we know about the site from our own sample, not from scanning it ---


class SiteFacts(SourceFacts):
    """Hand-made metadata. Evidence names the list it came from (data/sites.csv)."""

    child_directed: bool | None = None  # tagged as aimed at under-18s (K2)


class Facts(Strict):
    schema_version: Literal["1.4"] = FACTS_SCHEMA_VERSION
    target: str
    scan_date: date
    runtime: RuntimeFacts | None = None
    consent: ConsentFacts | None = None
    page: PageFacts | None = None
    transport: TransportFacts | None = None
    policy: PolicyFacts | None = None
    apk: ApkFacts | None = None
    site: SiteFacts | None = None
