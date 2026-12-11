"""Render an evidence report as Markdown for people to read and file."""

from __future__ import annotations

from typing import Any


def _cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _facts(facts: dict[str, Any]) -> str:
    if not facts:
        return "none recorded"
    parts = []
    for key, value in facts.items():
        if isinstance(value, dict):
            value = ", ".join(f"{k} {v}" for k, v in value.items()) or "none"
        elif isinstance(value, list):
            value = (
                "; ".join(
                    " ".join(str(v) for v in item.values()) if isinstance(item, dict) else str(item)
                    for item in value
                )
                or "none"
            )
        parts.append(f"{key.replace('_', ' ')}: {value}")
    return "; ".join(parts)


def render_markdown(report: dict[str, Any]) -> str:
    window = report["window"]
    summary = report["summary"]
    lines = [
        "# PACT evidence report",
        "",
        f"Window: {window['since'] or 'start of log'} to {window['until'] or 'now'}. "
        f"Generated {report['generated_at']}.",
        "",
        f"{summary['decisions']} decisions in the window. Decision log chain: "
        + ("verified intact." if summary["chain_ok"] else "**FAILED verification.**"),
        "",
        "By outcome: "
        + (", ".join(f"{k} {v}" for k, v in summary["by_outcome"].items()) or "none"),
        "",
        "## Gaps",
        "",
    ]
    if report["gaps"]:
        for gap in report["gaps"]:
            parts = []
            if gap["recorded_unknown"]:
                parts.append(f"{gap['recorded_unknown']} recorded as unknown")
            if gap["logged_before_tracking"]:
                parts.append(f"{gap['logged_before_tracking']} logged before commit tracking")
            lines.append(
                f"- **{gap['control']}:** {gap['decisions']} decisions cannot be traced to a "
                f"code commit ({', '.join(parts)}), from {gap['first_recorded_at']} to "
                f"{gap['last_recorded_at']} (between seq {gap['first_seq']} and "
                f"{gap['last_seq']}). {gap['why']}"
            )
    else:
        lines.append("None in this window.")
    lines += [
        "",
        "## Controls",
        "",
        "| Control | Status | Evidence in window | Limits |",
        "|---|---|---|---|",
    ]
    for control in report["controls"]:
        lines.append(
            f"| {control['id']} {_cell(control['title'])} | {_cell(control['status'])} "
            f"| {_cell(_facts(control['facts']))} | {_cell(control['limits'])} |"
        )

    for framework, items in report["frameworks"].items():
        lines += ["", f"## {framework}", "", "| Id | Item | PACT controls |", "|---|---|---|"]
        for item in items:
            controls = (
                ", ".join(f"{c['control']} ({c['coverage']})" for c in item["controls"]) or "none"
            )
            lines.append(f"| {item['id']} | {_cell(item['summary'])} | {controls} |")

    lines += ["", "## Flagged decisions", ""]
    if report["flagged_decisions"]:
        lines += [
            "| Seq | Time | Pipeline / step | Mode | Outcome | Reasons |",
            "|---|---|---|---|---|---|",
        ]
        for d in report["flagged_decisions"]:
            lines.append(
                f"| {d['seq']} | {d['recorded_at']} | {_cell(d['pipeline'])} / {_cell(d['step'])} "
                f"| {d['mode']} | {d['outcome']} | {_cell('; '.join(d['reasons'] or []))} |"
            )
        if report["flagged_total"] > len(report["flagged_decisions"]):
            lines.append("")
            lines.append(
                f"Showing {len(report['flagged_decisions'])} of {report['flagged_total']}."
            )
    else:
        lines.append("None in this window.")

    lines += ["", "## Notes", ""] + [f"- {note}" for note in report["notes"]]
    return "\n".join(lines) + "\n"
