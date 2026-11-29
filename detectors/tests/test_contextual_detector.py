
import pytest

from detectors.contextual_detector import detect_contextual


@pytest.mark.parametrize(
    ("column_name", "value", "expected_category"),
    [
        # Full personal names
        ("full_name", "Aarav Sharma", "NAME"),
        ("customer_name", "Aarav Sharma", "NAME"),
        ("employee_name", "Priya Das", "NAME"),
        ("customer_full_name", "Aarav Sharma", "NAME"),
        ("customerFullName", "Aarav Sharma", "NAME"),
        ("full_name", "Aarav Sharma Kumar", "NAME"),

        # Individual name fields
        ("first_name", "Aarav", "NAME"),
        ("last_name", "Sharma", "NAME"),
        ("middle_name", "Kumar", "NAME"),
        ("first_name", "John", "NAME"),

        # Invalid or ambiguous name values
        ("full_name", "John", None),
        ("full_name", "Aarav", None),
        ("full_name", "Aarav Sharma Kumar Singh", None),
        ("product_name", "Cotton Kurta", None),
        ("company_name", "Aarav Sharma", None),
        ("description", "Aarav Sharma", None),
        ("description", "", None),
        ("full_name", None, None),

        # Numbered addresses
        ("address_line", "12, MG Road, Indiranagar", "ADDRESS"),
        ("street_address", "24, Park Street", "ADDRESS"),
        ("home_address", "45, Gandhi Nagar", "ADDRESS"),
        ("billing_address", "12, MG Road, Bengaluru", "ADDRESS"),

        # Addresses without house numbers
        ("address_line", "MG Road, Indiranagar", "ADDRESS"),
        ("street_address", "Park Street, Kolkata", "ADDRESS"),

        # Address-like values without address column context
        ("product_description", "12, MG Road, Indiranagar", None),
        ("description", "45, Gandhi Nagar", None),

        # Invalid addresses
        ("address_line", "MG Road", None),
        ("address_line", "", None),
        ("address_line", None, None),
    ],
)
def test_detect_contextual(
    column_name,
    value,
    expected_category,
):
    result = detect_contextual(value, column_name)

    if expected_category is None:
        assert result is None
    else:
        assert result is not None
        category, confidence = result

        assert category == expected_category
        assert 0.0 <= confidence <= 1.0


def test_full_name_confidence():
    result = detect_contextual(
        "Aarav Sharma",
        "full_name",
    )

    assert result == ("NAME", 0.90)


def test_address_confidence():
    result = detect_contextual(
        "12, MG Road, Indiranagar",
        "address_line",
    )

    assert result == ("ADDRESS", 0.92)


def test_camel_case_column_normalization():
    result = detect_contextual(
        "Aarav Sharma",
        "fullName",
    )

    assert result is not None
    assert result[0] == "NAME"


def test_nested_column_name_detection():
    result = detect_contextual(
        "Aarav Sharma",
        "customer_full_name",
    )

    assert result is not None
    assert result[0] == "NAME"


def test_single_word_first_name():
    result = detect_contextual(
        "Aarav",
        "first_name",
    )

    assert result is not None
    assert result[0] == "NAME"


def test_single_word_not_detected_in_full_name():
    result = detect_contextual(
        "Aarav",
        "full_name",
    )

    assert result is None


def test_address_without_house_number():
    result = detect_contextual(
        "MG Road, Indiranagar",
        "address_line",
    )

    assert result is not None
    assert result[0] == "ADDRESS"
