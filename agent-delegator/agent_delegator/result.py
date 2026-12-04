"""The result contract every delegated runtime reports back in."""

import json
import re

RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "outcome": {"type": "string", "enum": ["success", "partial", "failure"]},
        "summary": {"type": "string"},
        "report": {"type": "string"},
        "testsPassed": {"type": ["integer", "null"]},
        "testsFailed": {"type": ["integer", "null"]},
        "needsAction": {"type": "boolean"},
        "nextSteps": {"type": "string"},
    },
    "required": ["outcome", "summary", "report", "testsPassed", "testsFailed", "needsAction", "nextSteps"],
    "additionalProperties": False,
}

EMPTY_RESULT = dict.fromkeys(["outcome", "summary", "report", "validation", "needsAction", "nextSteps"])

INSTRUCTIONS = """When you are done, make your final message a single JSON object with exactly these keys:
- "outcome": "success", "partial", or "failure" (whether the requested work itself succeeded)
- "summary": one sentence describing the result
- "report": what you changed or found, how you verified it, and anything left open
- "testsPassed", "testsFailed": counts from your last test run, or null if you ran no tests
- "needsAction": true if the delegating agent must decide or do something next
- "nextSteps": what should happen next, or an empty string"""

_FENCED = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


def first_line(text: str, limit: int = 160) -> str:
    """Return the first line of text, truncated to limit characters."""
    return text.strip().split("\n", 1)[0][:limit]


def build_prompt(instruction: str, delegated_by: str | None) -> str:
    """Wrap a delegated instruction with the autonomy note and the result contract.

    Args:
        instruction (str): What the delegating agent asked for.
        delegated_by (str | None): Harness of the delegating session, if known.

    Returns:
        (str): The prompt for the child's first turn.
    """
    source = f"a {delegated_by} session" if delegated_by else "another coding agent"
    return (
        f"This task was delegated to you by {source}. Work autonomously; nobody can answer questions "
        f"before you finish.\n\n{instruction}\n\n{INSTRUCTIONS}"
    )


def build_followup(message: str) -> str:
    """Append the result contract to a follow-up message for an existing child session."""
    return f"{message}\n\n{INSTRUCTIONS}"


def parse(text: str) -> dict:
    """Read the child's result object from its final message.

    The message is either the bare JSON object (runtimes with native schema output) or prose ending in a
    fenced JSON block. Anything else is kept verbatim as the report with an "unknown" outcome.

    Args:
        text (str): The child's final assistant message.

    Returns:
        (dict): outcome, summary, report, validation, needsAction, and nextSteps.
    """
    for candidate in (text.strip(), *reversed(_FENCED.findall(text))):
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and "outcome" in data:
            return {
                "outcome": data["outcome"],
                "summary": data.get("summary", ""),
                "report": data.get("report", ""),
                "validation": {
                    "testsPassed": data.get("testsPassed"),
                    "testsFailed": data.get("testsFailed"),
                },
                "needsAction": bool(data.get("needsAction")),
                "nextSteps": data.get("nextSteps", ""),
            }
    return {
        "outcome": "unknown",
        "summary": first_line(text, 200),
        "report": text,
        "validation": {"testsPassed": None, "testsFailed": None},
        "needsAction": True,
        "nextSteps": "",
    }
