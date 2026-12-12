import pytest

from pipeline.pii import redact, verhoeff_valid

# ----- should be redacted

@pytest.mark.parametrize("text, expected, kind", [
    ("मेरा ईमेल ram.kumar@gmail.com है", "मेरा ईमेल <EMAIL> है", "EMAIL"),
    ("call me 9876543210 now", "call me <PHONE> now", "PHONE"),
    ("फोन: +91 98765 43210", "फोन: <PHONE>", "PHONE"),
    ("phone 098765-43210.", "phone <PHONE>.", "PHONE"),
    ("919876543210 pe call karo", "<PHONE> pe call karo", "PHONE"),
    ("आधार 2345 6789 0124 है", "आधार <AADHAAR> है", "AADHAAR"),
    ("aadhaar: 234567890124", "aadhaar: <AADHAAR>", "AADHAAR"),
    ("PAN ABCDE1234F जमा करें", "PAN <PAN> जमा करें", "PAN"),
])
def test_should_redact(text, expected, kind):
    redacted, counts = redact(text)
    assert redacted == expected
    assert counts[kind] == 1


# ----- should NOT be redacted (non-PII numbers survive)

@pytest.mark.parametrize("text", [
    "2023 में भारत ने विश्व कप जीता",                        # year
    "कीमत ₹ 1,49,999 है",                                    # price
    "पिन कोड 110001, नई दिल्ली",                             # pincode
    "भारत ने 245/6 रन बनाए, जीत 12-05-2023 को मिली",         # score, date
    "टीके की 1,67,47,07,695 खुराकें दी गईं",                  # long count with commas
    "random 12 digits 2345 6789 0123 fail the checksum",      # invalid Aadhaar
    "ISBN 978-0-14-044913-6",                                 # ISBN
    "number 1234567890 does not start with 6-9",              # not a mobile number
    "98765432101234 is a longer digit run",                   # too long
    "@someUSER is a twitter handle, not an email",            # handle
    "ABCDE1234FG is not a PAN",                               # no word boundary
])
def test_should_not_redact(text):
    redacted, counts = redact(text)
    assert redacted == text
    assert not counts


def test_verhoeff():
    assert verhoeff_valid("234567890124")
    assert not verhoeff_valid("234567890123")
