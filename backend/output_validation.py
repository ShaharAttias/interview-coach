"""Checks on model output that are shared by all agents."""
import unicodedata

from pydantic import ValidationError

# Unicode names of letters start with their alphabet, for example
# "HEBREW LETTER ALEF". Hebrew interviews may also use English technical terms.
ALLOWED_ALPHABETS = {
    "en": ("LATIN", "MICRO SIGN"),
    "he": ("HEBREW", "LATIN", "MICRO SIGN"),
}


def has_unexpected_letters(text: str, language: str) -> bool:
    """Find letters from other alphabets, a sign of corrupted model output.

    Only letters are checked, so digits, punctuation and symbols are allowed.
    """
    return any(
        character.isalpha()
        and not unicodedata.name(character, "").startswith(
            ALLOWED_ALPHABETS[language]
        )
        for character in text
    )


def describe_validation_error(error: ValidationError) -> str:
    """List what was wrong without the input, which may repeat private details."""
    return "; ".join(
        f"{'.'.join(map(str, item['loc'])) or 'output'}: {item['type']}"
        if item["type"] != "value_error" else item["msg"]
        for item in error.errors(include_input=False)
    )


def normalize(text: str) -> str:
    """Ignore differences in letter case and spacing when comparing quotes."""
    return " ".join(text.casefold().split())


def is_supported_quote(quote: str, sources: list[str]) -> bool:
    """Check that a quote really appears in something the candidate provided."""
    # A single word, such as "I", would match almost any text and prove nothing.
    if len(quote.split()) < 2:
        return False

    return any(normalize(quote) in normalize(source) for source in sources)
