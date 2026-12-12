"""PACT's controls and how they map to NIST AI RMF 1.0 and OMB M-25-21.

Each control is something PACT actually does, with the evidence it leaves
in the decision log. Each mapping says whether the control covers the
framework item on its own ("covered") or supplies part of the evidence while
people or other tools do the rest ("partial"). Most are partial: PACT
records and enforces controls on pipeline steps; it does not test models,
run impact assessments or take appeals.

Framework summaries are short paraphrases, not quotes. The ids follow the
PACT control map; check them against NIST AI 100-1 (January 2023) and OMB
M-25-21 (April 2025) before citing them in a filing.
"""

from __future__ import annotations

from dataclasses import dataclass

NIST = "NIST AI RMF 1.0"
OMB = "OMB M-25-21"


@dataclass(frozen=True)
class Reference:
    framework: str
    id: str
    summary: str
    tag: str = ""  # tells apart two requirements that share a section id

    @property
    def key(self) -> str:
        return f"{self.framework} {self.id}" + (f" {self.tag}" if self.tag else "")


def _refs(framework: str, items: list[tuple[str, ...]]) -> dict[str, Reference]:
    refs = [Reference(framework, *item) for item in items]
    return {ref.key: ref for ref in refs}


REFERENCES: dict[str, Reference] = {
    **_refs(
        NIST,
        [
            ("GV 1.1", "Legal and regulatory requirements are understood and documented"),
            ("GV 1.2", "Trustworthy AI characteristics are built into policies and practices"),
            ("GV 1.4", "Risk outcomes are set through transparent policies and controls"),
            ("GV 1.5", "Ongoing monitoring and periodic review are planned"),
            ("GV 2.1", "Roles, responsibilities and lines of communication are documented"),
            ("GV 3.2", "Roles for human oversight of AI are defined"),
            ("GV 4.3", "Practices support testing, finding incidents and sharing information"),
            ("GV 6.1", "Policies cover risks from third parties"),
            ("GV 6.2", "There are contingency plans for failures in third-party systems"),
            ("MP 1.5", "Risk tolerances are set and documented"),
            ("MP 1.6", "System requirements are gathered and documented"),
            ("MP 3.5", "Human oversight processes are defined and documented"),
            ("MP 4.1", "Legal risks of components, including data sources, are mapped"),
            ("MP 4.2", "Internal risk controls for components are identified and documented"),
            ("MS 1.2", "The effectiveness of controls is reassessed"),
            ("MS 2.4", "The system's behavior in production is monitored"),
            ("MS 2.6", "The system can fail safely"),
            ("MS 2.7", "Security and resilience are evaluated"),
            ("MS 2.8", "Transparency and accountability risks are examined"),
            ("MS 2.10", "Privacy risk is examined and documented"),
            ("MS 2.11", "Fairness and bias are evaluated"),
            ("MS 3.1", "Existing and emerging risks are tracked over time"),
            ("MS 3.3", "Problems can be reported and outcomes appealed"),
            ("MS 4.3", "Changes in the system over time are documented"),
            ("MG 1.1", "It is decided whether the system should proceed"),
            ("MG 1.3", "Responses to high-priority risks are planned and documented"),
            ("MG 2.3", "Previously unknown risks are responded to"),
            ("MG 2.4", "Systems with bad outcomes can be superseded or switched off"),
            ("MG 3.1", "Third-party risks are monitored"),
            ("MG 3.2", "Pre-trained models in use are monitored"),
            ("MG 4.1", "Post-deployment monitoring, including overrides, is in place"),
            ("MG 4.3", "Incidents and errors are tracked and recovered from"),
        ],
    ),
    **_refs(
        OMB,
        [
            ("App. 2(a)", "Data used for AI is traceable and can be audited internally"),
            ("App. 2(d)(i)", "Government data is kept out of vendor model training"),
            ("App. 4(a)", "AI that does not meet the minimum practices can be stopped", "stop"),
            ("App. 4(b)(3)", "High-impact AI is monitored after deployment, with traceability"),
            ("App. 4(b)(5)", "Human oversight, intervention and a fail-safe are in place"),
            ("App. 4(b)(6)", "Negative impacts get timely human review and appeal"),
        ],
    ),
}

COVERED = "covered"
PARTIAL = "partial"


@dataclass(frozen=True)
class Control:
    id: str
    title: str
    what_pact_does: str
    limits: str
    maps_to: tuple[tuple[str, str], ...]  # (reference key, coverage)

    def references(self) -> list[tuple[Reference, str]]:
        return [(REFERENCES[key], coverage) for key, coverage in self.maps_to]


def _nist(*ids: str, covered: tuple[str, ...] = ()) -> tuple[tuple[str, str], ...]:
    return tuple((f"{NIST} {i}", COVERED if i in covered else PARTIAL) for i in ids)


def _omb(*ids: str) -> tuple[tuple[str, str], ...]:
    return tuple((f"{OMB} {i}", PARTIAL) for i in ids)


CONTROLS: tuple[Control, ...] = (
    Control(
        "PACT-POL-1",
        "Versioned policy as code",
        "Rules are YAML policy versions that cannot be edited once stored, each with a "
        "content digest; one version per policy is active and every decision names it.",
        "Policies encode rules people chose; finding the law behind them is a people task.",
        _nist(
            "GV 1.1",
            "GV 1.2",
            "GV 1.4",
            "MP 1.5",
            "MP 1.6",
            "MP 4.2",
            "MG 1.3",
            "MG 2.3",
            "MS 4.3",
            covered=("GV 1.4", "MP 4.2"),
        ),
    ),
    Control(
        "PACT-POL-2",
        "Deny-wins, fail-closed evaluation",
        "Every rule and check runs; any deny wins. A missing or crashing check counts as a "
        "deny, and a gated step with no active policy is denied.",
        "Fails safe at the control layer only; it does not test the model itself.",
        _nist("MS 2.6", "MG 2.4", "GV 6.2") + _omb("App. 4(a) stop", "App. 4(b)(5)"),
    ),
    Control(
        "PACT-CODE-1",
        "Decisions traced to the code that made them",
        "Every decision records the git commit of the running build, stamped into the image "
        "by CI, so each Python check traces to its exact source. Decisions with no commit "
        "are logged as unknown and reported as a gap.",
        "Names the commit; keeping that commit reviewable and the build reproducible is a "
        "source control and release task.",
        _nist("MS 4.3", "GV 1.4", "MS 2.8") + _omb("App. 4(b)(3)"),
    ),
    Control(
        "PACT-GATE-1",
        "Gate before risky steps",
        "Pipelines ask before a step runs and get allow, deny or require_review with reasons.",
        "The pipeline must obey the answer; PACT does not run the step itself.",
        _nist("GV 3.2", "MP 3.5", "MG 1.1") + _omb("App. 4(b)(5)"),
    ),
    Control(
        "PACT-WATCH-1",
        "Watch steps after they run",
        "Pipelines report steps after they run; PACT records whether policy allowed them.",
        "Shows control violations, not drift or model quality.",
        _nist("MS 2.4", "MG 3.2", "MG 4.1", "MS 3.1") + _omb("App. 4(b)(3)"),
    ),
    Control(
        "PACT-LOG-1",
        "Tamper-evident decision log",
        "Every decision is appended to a SHA-256 hash chain that the database will not let "
        "anyone update or delete; the chain can be re-verified online or from an export.",
        "Proves the record was not altered; it does not take complaints or open incidents.",
        _nist(
            "GV 1.4",
            "GV 1.5",
            "GV 4.3",
            "MS 1.2",
            "MS 2.8",
            "MS 3.3",
            "MG 4.3",
            covered=("GV 1.4", "MS 2.8"),
        )
        + _omb("App. 2(a)", "App. 4(b)(3)", "App. 4(b)(6)"),
    ),
    Control(
        "PACT-DATA-1",
        "Personal data detection and redaction",
        "Every step's context is scanned for personal and financial data; detected classes "
        "feed policy, and only the redacted context is logged.",
        "Covers data flowing through pipeline steps, not what a model memorized.",
        _nist("MS 2.10", "MS 2.7", covered=("MS 2.10",)),
    ),
    Control(
        "PACT-DATA-2",
        "Destination data boundaries",
        "A policy lists which data classes may go to each destination zone and denies the rest.",
        "Enforces flows; contract terms with vendors sit outside PACT.",
        _nist("GV 6.1", "MP 4.1", "MG 3.1", "MS 2.10", covered=("MS 2.10",)) + _omb("App. 2(d)(i)"),
    ),
    Control(
        "PACT-ACC-1",
        "Scoped API keys",
        "Every endpoint except health checks needs a key with the right scope; keys are "
        "stored only as hashes.",
        "Access control for PACT itself, not for the pipeline's own systems.",
        _nist("MS 2.7", "GV 2.1"),
    ),
    Control(
        "PACT-MODEL-1",
        "Approved model register",
        "Scoring steps are denied unless the model is in the register named in policy.",
        "Checks the model is approved; does not validate how it performs.",
        _nist("MG 1.1", "MG 3.2"),
    ),
    Control(
        "PACT-FAIR-1",
        "Protected attributes kept out of model inputs",
        "Training and inference steps are denied when protected attributes are model features.",
        "Checks inputs only; bias in outcomes needs testing that PACT does not do.",
        _nist("MS 2.11"),
    ),
)

CONTROLS_BY_ID: dict[str, Control] = {control.id: control for control in CONTROLS}
