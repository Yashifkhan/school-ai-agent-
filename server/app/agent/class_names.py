import re


_NUMBER_WORDS = {
    **dict(zip(
        (
            "zero", "one", "two", "three", "four", "five", "six",
            "seven", "eight", "nine", "ten", "eleven", "twelve",
            "thirteen", "fourteen", "fifteen", "sixteen", "seventeen",
            "eighteen", "nineteen", "twenty",
        ),
        range(21),
    )),
    **dict(zip(
        (
            "zeroth", "first", "second", "third", "fourth", "fifth",
            "sixth", "seventh", "eighth", "ninth", "tenth", "eleventh",
            "twelfth", "thirteenth", "fourteenth", "fifteenth", "sixteenth",
            "seventeenth", "eighteenth", "nineteenth", "twentieth",
        ),
        range(21),
    )),
}

CLASS_NUMBER_PATTERN = (
    r"(?:[0-9]+(?:st|nd|rd|th)?|"
    + "|".join(sorted(_NUMBER_WORDS, key=len, reverse=True))
    + ")"
)


def normalize_class_name(class_name: str) -> str:
    normalized = " ".join(class_name.casefold().split())
    normalized = re.sub(r"^(?:class|grade|standard)\s*", "", normalized)
    parts = [
        part
        for part in normalized.split()
        if part not in {"class", "grade", "standard"}
    ]

    if parts and len(parts) <= 2:
        part = parts[0]
        if part in _NUMBER_WORDS:
            number = str(_NUMBER_WORDS[part])
        else:
            numeric_name = re.fullmatch(r"0*(\d+)(?:st|nd|rd|th)?", part)
            if not numeric_name:
                return " ".join(parts)
            number = str(int(numeric_name.group(1)))

        return " ".join((number, *parts[1:]))

    return " ".join(parts)
