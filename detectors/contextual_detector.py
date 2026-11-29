
"""
Context-aware PII detection for names and postal addresses.

Uses column-name context and structural value patterns.
Does not depend on a fixed list of personal names.
"""

from __future__ import annotations

import re

NAME = "NAME"
ADDRESS = "ADDRESS"

_PERSON_NAME_WORDS = {
    "full_name",
    "first_name",
    "last_name",
    "middle_name",
    "person_name",
    "customer_name",
    "employee_name",
    "recipient_name",
    "contact_name",
    "patient_name",
    "guardian_name",
}

_PERSON_CONTEXT_WORDS = {
    "person",
    "customer",
    "employee",
    "recipient",
    "contact",
    "patient",
    "guardian",
}

_NAME_PART_WORDS = {
    "first",
    "last",
    "middle",
}

_NON_PERSON_NAME_WORDS = {
    "product",
    "item",
    "company",
    "business",
    "brand",
    "category",
    "department",
    "file",
    "table",
}

_ADDRESS_HINTS = {
    "address",
    "address_line",
    "street_address",
    "home_address",
    "residential_address",
    "mailing_address",
    "postal_address",
    "billing_address",
    "shipping_address",
}

_FULL_NAME_PATTERN = re.compile(
    r"^[A-Za-z][A-Za-z'.-]{1,30}"
    r"(?:\s+[A-Za-z][A-Za-z'.-]{1,30}){1,2}$"
)

_SINGLE_NAME_PATTERN = re.compile(
    r"^[A-Za-z][A-Za-z'.-]{1,30}$"
)

_NUMBERED_ADDRESS_PATTERN = re.compile(
    r"^\s*\d{1,5}[A-Za-z]?"
    r"\s*,\s*[A-Za-z0-9][A-Za-z0-9 .'-]{1,50}"
    r"(?:,\s*[A-Za-z0-9][A-Za-z0-9 .'-]{1,50})?\s*$"
)

_UNNUMBERED_ADDRESS_PATTERN = re.compile(
    r"^\s*[A-Za-z0-9][A-Za-z0-9 .'-]{1,50}"
    r"\s*,\s*[A-Za-z0-9][A-Za-z0-9 .'-]{1,50}\s*$"
)

_STREET_WORDS = {
    "road",
    "rd",
    "street",
    "st",
    "lane",
    "ln",
    "avenue",
    "ave",
    "cross",
    "layout",
    "nagar",
    "colony",
    "main",
    "highway",
    "hwy",
}


def _normalized_column(column_name: str) -> str:
    """Normalize snake_case, camelCase and punctuation to snake_case."""

    spaced = re.sub(
        r"(?<=[a-z0-9])(?=[A-Z])",
        "_",
        column_name,
    )

    return re.sub(
        r"[^a-z0-9]+",
        "_",
        spaced.lower(),
    ).strip("_")


def _is_person_name_column(normalized_column: str) -> bool:
    """Check whether column context strongly indicates a person's name."""

    if normalized_column in _PERSON_NAME_WORDS:
        return True

    words = set(normalized_column.split("_"))

    # Avoid classifying product_name or company_name as personal names.
    if words & _NON_PERSON_NAME_WORDS:
        return False

    return (
        "name" in words
        and bool(words & _PERSON_CONTEXT_WORDS)
    )


def _is_single_name_column(normalized_column: str) -> bool:
    """Single-word names are allowed only in individual name fields."""

    words = set(normalized_column.split("_"))
    return bool(words & _NAME_PART_WORDS)


def _contains_street_word(text: str) -> bool:
    """Check for recognizable street or locality terminology."""

    words = {
        word.lower()
        for word in re.findall(r"[A-Za-z]+", text)
    }

    return bool(words & _STREET_WORDS)


def detect_contextual(
    value: object,
    column_name: str,
) -> tuple[str, float] | None:
    """
    Return (category, confidence) for a contextual match, or None.

    Column context is mandatory. Values alone are not enough to classify
    arbitrary text as a personal name or postal address.
    """

    if value is None:
        return None

    text = str(value).strip()

    if not text:
        return None

    normalized_column = _normalized_column(column_name)

    # Personal name detection.
    if _is_person_name_column(normalized_column):

        if _is_single_name_column(normalized_column):
            if _SINGLE_NAME_PATTERN.fullmatch(text):
                return NAME, 0.90

        elif _FULL_NAME_PATTERN.fullmatch(text):
            return NAME, 0.90

    # Postal address detection.
    if normalized_column in _ADDRESS_HINTS:

        numbered_match = _NUMBERED_ADDRESS_PATTERN.fullmatch(text)
        unnumbered_match = _UNNUMBERED_ADDRESS_PATTERN.fullmatch(text)

        if numbered_match or unnumbered_match:
            if _contains_street_word(text):
                return ADDRESS, 0.92

    return None
