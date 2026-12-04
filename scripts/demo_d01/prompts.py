"""Compose one explicit request without changing the frozen base prompt."""

from .common import ROOT

# Same conservative character budget used by the existing request client.
PROMPT_CHARACTER_LIMIT = 4000
ADDITIONAL_HEADING = "\n\nAdditional instructions for this generation:\n"


def base_prompt():
    # Preserve line endings so an empty addition keeps historical consent hashes.
    return (ROOT / "scripts/g01b/prompt.txt").read_bytes().decode("utf-8")


def validate_prompt(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Prompt must contain text")
    if len(text) > PROMPT_CHARACTER_LIMIT:
        raise ValueError("Combined prompt exceeds the app's 4,000-character limit")
    return text


def compose_prompt(base, additional=""):
    if not isinstance(additional, str):
        raise ValueError("Additional instructions must be text")
    additional = additional.strip()
    return validate_prompt(base + ADDITIONAL_HEADING + additional if additional else base)
