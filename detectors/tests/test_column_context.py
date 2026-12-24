
import pytest

from detectors.column_classifier import classify_column


def _categories(findings):
    return {finding.category for finding in findings}


def test_email_column_name_alone_does_not_trigger_detection():
    values = [f"ordinary_value_{i}" for i in range(100)]

    findings = classify_column("email", values)

    assert "EMAIL" not in _categories(findings)


def test_email_values_detected_without_email_column_name():
    values = (
        [f"user{i}@example.com" for i in range(40)]
        + [f"ordinary_value_{i}" for i in range(60)]
    )

    findings = classify_column("description", values, min_ratio=0.30)

    assert "EMAIL" in _categories(findings)


def test_product_names_are_not_classified_as_person_names():
    values = [
        "Cotton Kurta",
        "Running Shoes",
        "Steel Water Bottle",
        "Bluetooth Speaker",
    ] * 25

    findings = classify_column("product_name", values)

    assert "NAME" not in _categories(findings)


@pytest.mark.xfail(
    strict=True,
    reason=(
        "Known limitation: title-case phrases in a person-name column "
        "can match the current full-name regex."
    ),
)
def test_customer_name_column_with_non_name_values_is_not_flagged():
    values = [
        "Order delayed",
        "Payment failed",
        "Refund status",
        "Product query",
    ] * 25

    findings = classify_column("customer_name", values)

    assert "NAME" not in _categories(findings)


def test_masked_emails_are_not_misclassified_as_valid_emails():
    values = [
        "u***@example.com",
        "user***@example.com",
        "hidden@example",
        "[REDACTED]",
    ] * 25

    findings = classify_column("email", values)

    assert "EMAIL" not in _categories(findings)


def test_plain_email_values_inside_sentences_are_not_detected():
    values = [
        "Contact us at support@example.com",
        "Reach user@example.org for assistance",
    ] * 50

    findings = classify_column("description", values, min_ratio=0.30)

    assert "EMAIL" not in _categories(findings)
