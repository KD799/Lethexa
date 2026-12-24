
"""
Tests for PII detection in mixed-content database columns.

These tests verify how the column classifier behaves when PII values
are mixed with ordinary values, NULLs, or other PII categories.
"""

from detectors.column_classifier import classify_column


def _find_category(findings, category):
    return next(
        (finding for finding in findings if finding.category == category),
        None,
    )


def test_detects_email_when_40_percent_of_column_contains_emails():
    values = (
        [f"user{i}@example.com" for i in range(40)]
        + [f"ordinary_value_{i}" for i in range(60)]
    )

    findings = classify_column("contact", values, min_ratio=0.30)

    email = _find_category(findings, "EMAIL")

    assert email is not None
    assert email.sample_size == 100
    assert email.matched_count == 40


def test_does_not_flag_email_below_30_percent_threshold():
    values = (
        [f"user{i}@example.com" for i in range(20)]
        + [f"ordinary_value_{i}" for i in range(80)]
    )

    findings = classify_column("contact", values, min_ratio=0.30)

    assert _find_category(findings, "EMAIL") is None


def test_null_values_are_excluded_from_match_ratio():
    values = (
        [f"user{i}@example.com" for i in range(50)]
        + [None] * 50
    )

    findings = classify_column("contact", values, min_ratio=0.30)

    email = _find_category(findings, "EMAIL")

    assert email is not None
    assert email.sample_size == 50
    assert email.matched_count == 50


def test_detects_multiple_pii_categories_in_one_column():
    values = (
        [f"user{i}@example.com" for i in range(40)]
        + [f"987654{i:04d}" for i in range(40)]
        + [f"ordinary_value_{i}" for i in range(20)]
    )

    findings = classify_column("mixed_contact", values, min_ratio=0.30)

    categories = {finding.category for finding in findings}

    assert "EMAIL" in categories
    assert "PHONE" in categories

    email = _find_category(findings, "EMAIL")
    phone = _find_category(findings, "PHONE")

    assert email.matched_count == 40
    assert phone.matched_count == 40


def test_does_not_flag_credit_card_at_10_percent_match_ratio():
    # This is a test card number that passes Luhn.
    card_values = ["4111111111111111"] * 10

    ordinary_values = [
        f"REF-{i:06d}" for i in range(90)
    ]

    findings = classify_column(
        "transaction_reference",
        card_values + ordinary_values,
    )

    assert _find_category(findings, "CREDIT_CARD") is None


def test_empty_and_null_only_column_returns_no_findings():
    values = [None, None, "", "   ", None]

    findings = classify_column("contact", values, min_ratio=0.30)

    assert findings == []


def test_exactly_30_percent_matches_meets_threshold():
    values = (
        [f"user{i}@example.com" for i in range(30)]
        + [f"ordinary_value_{i}" for i in range(70)]
    )

    findings = classify_column(
        "contact",
        values,
        min_ratio=0.30,
    )

    email = _find_category(findings, "EMAIL")

    assert email is not None
    assert email.matched_count == 30
    assert email.sample_size == 100


def test_values_above_sample_limit_use_bounded_sample():
    values = (
        [f"user{i}@example.com" for i in range(600)]
        + [f"ordinary_value_{i}" for i in range(600)]
    )

    findings = classify_column(
        "contact",
        values,
        max_sample=500,
        min_ratio=0.30,
    )

    email = _find_category(findings, "EMAIL")

    assert email is not None
    assert email.sample_size == 500
    assert 0 < email.matched_count <= 500


def test_25_percent_lookalike_noise_is_not_flagged():
    values = (
        [f"user{i}@example.com" for i in range(25)]
        + [f"ordinary_value_{i}" for i in range(75)]
    )

    findings = classify_column("reference_code", values)

    assert _find_category(findings, "EMAIL") is None


def test_35_percent_mixed_pan_column_is_flagged():
    values = (
        ["ABCDE1234F"] * 35
        + [f"ordinary_value_{i}" for i in range(65)]
    )

    findings = classify_column("tax_ref", values, min_ratio=0.30)

    pan = _find_category(findings, "PAN")

    assert pan is not None
    assert pan.matched_count == 35
    assert pan.sample_size == 100


def test_three_category_mixed_column_detects_all_at_default_threshold():
    values = (
        [f"user{i}@example.com" for i in range(30)]
        + [f"987654{i:04d}" for i in range(30)]
        + ["ABCDE1234F"] * 20
        + [f"ordinary_value_{i}" for i in range(20)]
    )

    findings = classify_column("notes", values, min_ratio=0.30)
    categories = {f.category for f in findings}

    assert "EMAIL" in categories
    assert "PHONE" in categories
    assert "PAN" not in categories  # 20% < 30% default threshold
