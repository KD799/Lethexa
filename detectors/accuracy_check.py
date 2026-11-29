
"""
Lethexa accuracy check.

Runs the column classifier on every column of the synthetic dataset
and compares the results with the ground-truth labels.

Run from the repository root:
    python -m detectors.accuracy_check
    python -m detectors.accuracy_check --write docs/accuracy-report.md

Metrics are calculated at column level:
    TP = PII column detected with the correct category
    FP = clean column flagged, or a column flagged with a wrong category
    FN = PII column not detected with the correct category

Precision = TP / (TP + FP)
Recall = TP / (TP + FN)

Value-level results are reported separately.
All results are based on synthetic data and do not represent
real-world detection accuracy.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from data.generate_synthetic import (
    DEFAULT_CUSTOMERS,
    DEFAULT_SEED,
    DETECTABLE,
    OTHER_PII,
    Table,
    build_dataset,
    labels_for,
)

from detectors.column_classifier import (
    DEFAULT_MIN_RATIO,
    classify_column,
)

from detectors.contextual_detector import detect_contextual
from detectors.rules import detect


TARGET_PRECISION = 0.90
TARGET_RECALL = 0.80

SWEEP_RATIOS = [
    0.05,
    0.10,
    0.20,
    0.30,
    0.50,
    0.70,
    0.90,
]


@dataclass
class Counts:
    tp: int = 0
    fp: int = 0
    fn: int = 0

    @property
    def precision(self) -> float | None:
        denominator = self.tp + self.fp
        return self.tp / denominator if denominator else None

    @property
    def recall(self) -> float | None:
        denominator = self.tp + self.fn
        return self.tp / denominator if denominator else None


@dataclass
class Evaluation:
    min_ratio: float
    per_category: dict[str, Counts]
    false_positives: list[str]
    misses: list[str]
    uncovered: list[str]

    @property
    def total(self) -> Counts:
        counts = Counts()

        for category_counts in self.per_category.values():
            counts.tp += category_counts.tp
            counts.fp += category_counts.fp
            counts.fn += category_counts.fn

        return counts

    @property
    def coverage(self) -> float | None:
        total = self.total
        denominator = total.tp + total.fn + len(self.uncovered)

        return total.tp / denominator if denominator else None


def _is_empty(value: object) -> bool:
    return value is None or str(value).strip() == ""


def _column_values(table: Table, index: int) -> list[object]:
    return [row[index] for row in table.rows]


def evaluate(
    tables: list[Table],
    min_ratio: float = DEFAULT_MIN_RATIO,
) -> Evaluation:

    labels = labels_for(tables)

    per_category = {
        category: Counts()
        for category in DETECTABLE
    }

    false_positives: list[str] = []
    misses: list[str] = []
    uncovered: list[str] = []

    for table in tables:
        for index, column in enumerate(table.columns):

            key = f"{table.name}.{column.name}"
            label = labels[key]

            values = [
                value
                for value in _column_values(table, index)
                if not _is_empty(value)
            ]

            # Run the actual column-level classifier.
            findings = classify_column(
                column.name,
                values,
                min_ratio=min_ratio,
            )

            predicted = {
                finding.category
                for finding in findings
            }

            # PII categories supported by the classifier.
            if label in DETECTABLE:

                if label in predicted:
                    per_category[label].tp += 1
                else:
                    per_category[label].fn += 1
                    misses.append(
                        f"{key} (expected {label})"
                    )

                # Wrong additional categories are false positives.
                for predicted_category in predicted:

                    if predicted_category != label:
                        per_category[predicted_category].fp += 1

                        false_positives.append(
                            f"{key} (predicted {predicted_category}, "
                            f"expected {label})"
                        )

            # PII categories without a supported detector.
            elif label in OTHER_PII:

                uncovered.append(
                    f"{key} ({label})"
                )

                # Any prediction on this column is still incorrect.
                for predicted_category in predicted:
                    per_category[predicted_category].fp += 1

                    false_positives.append(
                        f"{key} (predicted {predicted_category}, "
                        f"expected {label})"
                    )

            # Clean columns must not be flagged.
            elif label == "NONE":

                for predicted_category in predicted:
                    per_category[predicted_category].fp += 1

                    false_positives.append(
                        f"{key} (predicted {predicted_category}, "
                        f"expected NONE)"
                    )

    return Evaluation(
        min_ratio=min_ratio,
        per_category=per_category,
        false_positives=false_positives,
        misses=misses,
        uncovered=uncovered,
    )


def value_level(tables: list[Table]):
    """
    Evaluate individual values.

    Returns:
        found:
            category -> [values detected, values checked]

        flagged_clean:
            [(column, values flagged, values checked)]
    """

    labels = labels_for(tables)

    found = {
        category: [0, 0]
        for category in DETECTABLE
    }

    flagged_clean: list[tuple[str, int, int]] = []

    for table in tables:
        for index, column in enumerate(table.columns):

            key = f"{table.name}.{column.name}"
            label = labels[key]

            values = [
                value
                for value in _column_values(table, index)
                if not _is_empty(value)
            ]

            if label in DETECTABLE:

                # DOB is evaluated using column context.
                if label == "DATE_OF_BIRTH":
                    continue

                for value in values:

                    categories = {
                        match.category
                        for match in detect(value)
                    }

                    contextual = detect_contextual(
                        value,
                        column.name,
                    )

                    if contextual is not None:
                        categories.add(contextual[0])

                    if label in categories:
                        found[label][0] += 1

                    found[label][1] += 1

            elif label == "NONE":

                flagged = 0

                for value in values:

                    has_rule_detection = bool(detect(value))

                    has_contextual_detection = (
                        detect_contextual(
                            value,
                            column.name,
                        ) is not None
                    )

                    if (
                        has_rule_detection
                        or has_contextual_detection
                    ):
                        flagged += 1

                if flagged:
                    flagged_clean.append(
                        (key, flagged, len(values))
                    )

    return found, flagged_clean


def _pct(value: float | None) -> str:
    if value is None:
        return "n/a"

    return f"{value * 100:.1f}%"


def _status(value: float | None, target: float) -> str:
    if value is None:
        return "n/a"

    return "PASS" if value >= target else "FAIL"


def build_report(
    seed: int = DEFAULT_SEED,
    n_customers: int = DEFAULT_CUSTOMERS,
    min_ratio: float = DEFAULT_MIN_RATIO,
) -> str:

    tables = build_dataset(seed, n_customers)

    result = evaluate(tables, min_ratio)

    found, flagged_clean = value_level(tables)

    total = result.total

    n_columns = sum(
        len(table.columns)
        for table in tables
    )

    n_pii = (
        total.tp
        + total.fn
        + len(result.uncovered)
    )

    lines = [
        "# Lethexa detector accuracy report",
        "",
        (
            f"Dataset: seed {seed}, {n_customers} customers, "
            f"{len(tables)} tables, {n_columns} columns "
            f"({n_pii} hold PII). "
            f"Column threshold: {min_ratio:.0%} of values must match."
        ),
        "",
        "## Result against the PRD targets",
        "",
        "| Measure | Result | Target | Status |",
        "|---|---|---|---|",
        (
            f"| Column precision | {_pct(total.precision)} "
            f"| at least {TARGET_PRECISION:.0%} "
            f"| {_status(total.precision, TARGET_PRECISION)} |"
        ),
        (
            f"| Column recall | {_pct(total.recall)} "
            f"| at least {TARGET_RECALL:.0%} "
            f"| {_status(total.recall, TARGET_RECALL)} |"
        ),
        (
            f"| Coverage of all PII columns | {_pct(result.coverage)} "
            f"| none set | info |"
        ),
        "",
        "## Per category",
        "",
        (
            "| Category | Found | Missed | Wrong | "
            "Precision | Recall | Values detected |"
        ),
        "|---|---|---|---|---|---|---|",
    ]

    for category in DETECTABLE:

        counts = result.per_category[category]

        detected, checked = found[category]

        if category == "DATE_OF_BIRTH":
            value_share = "n/a (needs column name)"
        else:
            value_share = (
                _pct(detected / checked)
                if checked
                else "n/a"
            )

        lines.append(
            f"| {category} | {counts.tp} | {counts.fn} "
            f"| {counts.fp} | {_pct(counts.precision)} "
            f"| {_pct(counts.recall)} | {value_share} |"
        )

    lines += [
        "",
        "## Not covered yet",
        "",
    ]

    lines += (
        [f"- {item}" for item in result.uncovered]
        or ["- none"]
    )

    lines += [
        "",
        "## Mistakes",
        "",
    ]

    lines += [
        f"- False positive: {item}"
        for item in result.false_positives
    ]

    lines += [
        f"- Missed: {item}"
        for item in result.misses
    ]

    if not result.false_positives and not result.misses:
        lines.append("- none")

    lines += [
        "",
        "## Look-alike columns",
        "",
        (
            "Clean columns where some individual values happen "
            "to look like PII. The column threshold should prevent "
            "these columns from being flagged."
        ),
        "",
    ]

    if flagged_clean:

        lines += [
            "| Column | Values flagged | Checked | Share |",
            "|---|---|---|---|",
        ]

        for key, flagged, checked in flagged_clean:
            lines.append(
                f"| {key} | {flagged} | {checked} "
                f"| {_pct(flagged / checked)} |"
            )

    else:
        lines.append("- none")

    lines += [
        "",
        "## Threshold sensitivity",
        "",
        (
            "What happens if we change how much of a column "
            "must match before it is flagged."
        ),
        "",
        "| Threshold | Precision | Recall | Wrong flags | Missed |",
        "|---|---|---|---|---|",
    ]

    for ratio in SWEEP_RATIOS:

        evaluation = evaluate(tables, ratio)

        marker = (
            " (current)"
            if abs(ratio - min_ratio) < 1e-9
            else ""
        )

        lines.append(
            f"| {ratio:.0%}{marker} "
            f"| {_pct(evaluation.total.precision)} "
            f"| {_pct(evaluation.total.recall)} "
            f"| {len(evaluation.false_positives)} "
            f"| {len(evaluation.misses)} |"
        )

    lines.append("")

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:

    parser = argparse.ArgumentParser(
        description=(
            "Measure detector accuracy on the synthetic dataset."
        )
    )

    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
    )

    parser.add_argument(
        "--customers",
        type=int,
        default=DEFAULT_CUSTOMERS,
    )

    parser.add_argument(
        "--min-ratio",
        type=float,
        default=DEFAULT_MIN_RATIO,
    )

    parser.add_argument(
        "--write",
        type=Path,
        help=(
            "Also save the report, e.g. "
            "docs/accuracy-report.md"
        ),
    )

    args = parser.parse_args(argv)

    report = build_report(
        args.seed,
        args.customers,
        args.min_ratio,
    )

    print(report)

    if args.write:

        args.write.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        args.write.write_text(
            report,
            encoding="utf-8",
        )

        print(f"Saved to {args.write}")


if __name__ == "__main__":
    main()
