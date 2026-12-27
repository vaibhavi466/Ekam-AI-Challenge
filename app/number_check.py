"""Find numbers in an answer that never appeared in the evidence."""
import re

SMALL_MONEY_UNIT = re.compile(r"paise|paisa|cents\b", re.I)
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers(text: str) -> set[float]:
    """Pull out every number: "Rs 2,35,196" and "235196.00" both become 235196.0."""
    return {float(match.replace(",", "")) for match in NUMBER.findall(text)}


def unsupported_numbers(answer: str, evidence: list[str]) -> set[float]:
    """Numbers in `answer` that are not in any evidence text."""
    supported: set[float] = set()
    for text in evidence:
        supported |= numbers(text)
    # 24-hour times are often rewritten: 21:00 in the data is "9 PM" in the answer.
    supported |= {hour - 12 for hour in supported if 13 <= hour <= 23}
    # Prices kept in paise or cents are told to the customer in rupees or dollars.
    if any(SMALL_MONEY_UNIT.search(text) for text in evidence):
        supported |= {number / 100 for number in supported}
    # Small counts such as "2 options" are the model counting rows, not a stored fact.
    return {n for n in numbers(answer) - supported if n > 3}
