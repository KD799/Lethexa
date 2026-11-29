
"""
Lethexa PII detection (column-level classification).

Combines:
- Existing structured-value rules.
- DOB detection using column context and plausible dates.
- Contextual NAME and ADDRESS detection.

Sampling uses reservoir sampling. Findings contain counts and reasons,
never the sampled values.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Iterable

from detectors.rules import detect
from detectors.contextual_detector import detect_contextual

DEFAULT_MIN_RATIO = 0.3
DEFAULT_MAX_SAMPLE = 1000
NAME_BOOST = 0.05

DOB_CATEGORY = "DATE_OF_BIRTH"
DOB_CONFIDENCE = 0.85
MAX_AGE_YEARS = 120

_NAME_CATEGORY = "NAME"
_ADDRESS_CATEGORY = "ADDRESS"

_DOB_NAME_WORDS = {"dob", "birth", "birthday", "birthdate", "born"}
_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y")

_NAME_HINTS = {
    "EMAIL": {"email", "mail"},
    "PHONE": {"phone", "mobile", "tel", "whatsapp"},
    "PAN": {"pan"},
    "AADHAAR": {"aadhaar", "aadhar", "uid"},
    "CREDIT_CARD": {"card", "credit"},
    "IP_ADDRESS": {"ip"},
}


@dataclass(frozen=True)
class ColumnFinding:
    column: str
    category: str
    confidence: float
    reason: str
    sample_size: int
    matched_count: int


def _is_empty(value: object) -> bool:
    return value is None or str(value).strip() == ""


def _name_words(column_name: str) -> set[str]:
    """'customerEmail' -> {'customer', 'email'}."""
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", column_name)
    return {
        word
        for word in re.split(r"[^a-z0-9]+", spaced.lower())
        if word
    }


def _as_date(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()

    if isinstance(value, date):
        return value

    text = str(value).strip()[:10]

    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue

    return None


def _is_plausible_birth_date(value: object, today: date) -> bool:
    parsed = _as_date(value)

    if parsed is None:
        return False

    earliest_date = date(today.year - MAX_AGE_YEARS, 1, 1)
    return earliest_date <= parsed <= today


def _reservoir_sample(
    values: Iterable[object],
    max_sample: int,
) -> list[object]:
    """Select up to max_sample non-empty values reproducibly."""
    rng = random.Random(0)
    reservoir: list[object] = []
    seen = 0

    for value in values:
        if _is_empty(value):
            continue

        seen += 1

        if len(reservoir) < max_sample:
            reservoir.append(value)
        else:
            replacement_index = rng.randrange(seen)

            if replacement_index < max_sample:
                reservoir[replacement_index] = value

    return reservoir


def classify_column(
    column_name: str,
    values: Iterable[object],
    *,
    min_ratio: float = DEFAULT_MIN_RATIO,
    max_sample: int = DEFAULT_MAX_SAMPLE,
) -> list[ColumnFinding]:
    """Return PII findings for one column, most confident first."""

    if (
        isinstance(min_ratio, bool)
        or not isinstance(min_ratio, (int, float))
        or not 0.0 <= min_ratio <= 1.0
    ):
        raise ValueError("min_ratio must be a number between 0.0 and 1.0")

    if (
        isinstance(max_sample, bool)
        or not isinstance(max_sample, int)
        or max_sample <= 0
    ):
        raise ValueError("max_sample must be a positive integer")

    words = _name_words(column_name)
    dob_hint = bool(words & _DOB_NAME_WORDS)
    today = date.today()

    sampled_values = _reservoir_sample(values, max_sample)
    checked = len(sampled_values)

    if checked == 0:
        return []

    dob_count = 0
    match_counts: dict[str, int] = {}
    confidence_sums: dict[str, float] = {}

    contextual_counts: dict[str, int] = {}
    contextual_confidences: dict[str, float] = {}

    for value in sampled_values:
        # Existing structured PII rules.
        for match in detect(value):
            match_counts[match.category] = (
                match_counts.get(match.category, 0) + 1
            )
            confidence_sums[match.category] = (
                confidence_sums.get(match.category, 0.0)
                + match.confidence
            )

        # New contextual NAME and ADDRESS detection.
        contextual_match = detect_contextual(value, column_name)

        if contextual_match is not None:
            category, confidence = contextual_match
            contextual_counts[category] = (
                contextual_counts.get(category, 0) + 1
            )
            contextual_confidences[category] = (
                contextual_confidences.get(category, 0.0)
                + confidence
            )

        if dob_hint and _is_plausible_birth_date(value, today):
            dob_count += 1

    findings: list[ColumnFinding] = []

    # Existing rule-based categories.
    for category, count in match_counts.items():
        ratio = count / checked

        if ratio < min_ratio:
            continue

        average = confidence_sums[category] / count
        confidence = average * ratio

        reason = (
            f"{count} of {checked} sampled values match "
            f"{category} rules (average rule confidence {average:.2f})"
        )

        if words & _NAME_HINTS.get(category, set()):
            confidence = min(1.0, confidence + NAME_BOOST)
            reason += f"; column name also suggests {category}"

        findings.append(
            ColumnFinding(
                column=column_name,
                category=category,
                confidence=round(confidence, 2),
                reason=reason,
                sample_size=checked,
                matched_count=count,
            )
        )

    # Contextual categories.
    for category, count in contextual_counts.items():
        ratio = count / checked

        if ratio < min_ratio:
            continue

        average = contextual_confidences[category] / count
        confidence = average * ratio

        findings.append(
            ColumnFinding(
                column=column_name,
                category=category,
                confidence=round(confidence, 2),
                reason=(
                    f"{count} of {checked} sampled values match "
                    f"{category} contextual patterns"
                ),
                sample_size=checked,
                matched_count=count,
            )
        )

    # Existing DOB classification.
    if dob_hint and dob_count and dob_count / checked >= min_ratio:
        findings.append(
            ColumnFinding(
                column=column_name,
                category=DOB_CATEGORY,
                confidence=round(
                    DOB_CONFIDENCE * dob_count / checked,
                    2,
                ),
                reason=(
                    f"{dob_count} of {checked} sampled values are dates "
                    f"in a plausible birth-date range; column name "
                    f"suggests date of birth"
                ),
                sample_size=checked,
                matched_count=dob_count,
            )
        )

    return sorted(
        findings,
        key=lambda finding: (-finding.confidence, finding.category),
    )
