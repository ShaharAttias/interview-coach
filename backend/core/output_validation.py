"""Checks on model output that are shared by all agents."""
import re
import unicodedata

from pydantic import ValidationError

# Unicode names of letters start with their alphabet, for example
# "HEBREW LETTER ALEF". Hebrew interviews may also use English technical terms.
ALLOWED_ALPHABETS = {
    "en": ("LATIN", "MICRO SIGN"),
    "he": ("HEBREW", "LATIN", "MICRO SIGN"),
}

# Words that do not change what a text is about.
SMALL_WORDS = set("a an the this that these your you את של זה זו הזה הזו שלך".split())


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


def is_similar(first: str, second: str) -> bool:
    """Find texts that use almost exactly the same words.

    One different word usually changes the subject ("fix the search" and "fix the
    login"), so at least 90% of the words must be shared.
    """
    first_words, second_words = (
        set(re.findall(r"\w+", text.casefold())) - SMALL_WORDS
        for text in (first, second)
    )

    if not first_words or not second_words:
        return normalize(first) == normalize(second)

    shared = len(first_words & second_words)
    return shared / len(first_words | second_words) >= 0.9


def is_supported_quote(quote: str, sources: list[str]) -> bool:
    """Check that a quote really appears in something the candidate provided."""
    # A single word, such as "I", would match almost any text and prove nothing.
    if len(quote.split()) < 2:
        return False

    return any(normalize(quote) in normalize(source) for source in sources)
