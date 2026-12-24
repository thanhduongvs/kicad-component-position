"""Sort order of the BOM: by category, then by value.

Resistors, capacitors and inductors are sorted by their numeric value from
small to large, everything else by natural order (P2 before P10).
"""
import re

# (category name, unit, reference prefixes)
VALUE_CATEGORIES = [
    ('resistor', 'R', ('R', 'RV')),
    ('capacitor', 'F', ('C',)),
    ('inductor', 'H', ('L',)),
]

_UNIT = r"(?:[Oo][Hh][Mm][Ss]?|[rR\u03a9\u2126fFhH])"
# "4K7", "0R", "1R5", "100mR", "5.6 uH", "1uF/25V" (text may follow the value)
_VALUE_REGEX = re.compile(
    r"^\s*(?P<num>\d+(?:[.,]\d+)?|\.\d+)"
    r"\s*(?P<prefix>[Mm][Ee][Gg][Aa]?|[pPnNuU\u03bc\u00b5mMkKgG])?"
    r"\s*" + _UNIT + r"?"
    r"(?:(?<=[^\d\s.,])(?P<post>\d+))?"
    r"\s*" + _UNIT + r"?"
    r"(?![A-Za-z0-9])")
# "R010" is 0.010 Ohm
_LEADING_R_REGEX = re.compile(r"^\s*[rR](\d+)(?![A-Za-z0-9])")

_PREFIXES = {
    'p': 1e-12, 'n': 1e-9, 'u': 1e-6, '\u03bc': 1e-6, '\u00b5': 1e-6,
    'm': 1e-3, 'k': 1e3, 'g': 1e9,
}

# Rating after the value: "10K/0.25W", "1uF/25V", "1uH/1.2A"
_RATING_REGEXES = {
    unit: re.compile(
        r"(?:(\d+)/)?(\d+(?:\.\d+)?)\s*([mk])?" + letter +
        r"(\d*)(?![A-Za-z])", re.IGNORECASE)
    for unit, letter in (('R', 'W'), ('F', 'V'), ('H', 'A'))
}


def natural_key(text):
    """R10 -> ['r', 10, ''], so that R2 comes before R10"""
    return [int(t) if t.isdecimal() else t.lower()
            for t in re.split(r'([0-9]+)', text)]


def _parse_rating(text, unit):
    match = _RATING_REGEXES[unit].search(text)
    if not match:
        return 0.0
    numerator, number, prefix, post = match.groups()
    if post and '.' not in number:
        number += '.' + post  # "6V3"
    rating = float(number)
    if numerator and unit == 'R' and rating:
        rating = float(numerator) / rating  # "1/4W"
    return rating * {'m': 1e-3, 'k': 1e3}.get((prefix or '').lower(), 1)


def parse_value(text, unit):
    """
    Parse the value of a resistor ('R'), capacitor ('F') or inductor ('H').
    Returns (value, rating), or None if the text is not a number:
    parse_value('4K7', 'R') -> (4700.0, 0.0)
    parse_value('1uF/25V', 'F') -> (1e-06, 25.0)
    """
    match = _LEADING_R_REGEX.match(text) if unit == 'R' else None
    if match:
        value = float('0.' + match.group(1))
    else:
        match = _VALUE_REGEX.match(text)
        if not match:
            return None
        number = match.group('num').replace(',', '.')
        if match.group('post') and '.' not in number:
            number += '.' + match.group('post')
        prefix = match.group('prefix') or ''
        if prefix.lower().startswith('meg') or (prefix == 'M' and unit == 'R'):
            multiplier = 1e6
        else:
            multiplier = _PREFIXES.get(prefix.lower(), 1)
        # Rounding makes 1uF and 1000nF exactly equal
        value = float('%.12g' % (float(number) * multiplier))
    return value, _parse_rating(text[match.end():], unit)


def _category_and_unit(category, ref):
    category = category.strip().lower()
    if category == '~':
        category = ''
    if category.endswith('s'):
        category = category[:-1]  # "Resistors" is the same as "Resistor"

    for name, unit, _ in VALUE_CATEGORIES:
        if name in category:
            return category, unit
    # Empty or other category: recognize R, C and L by their reference
    ref_prefix = re.match(r'[A-Za-z]*', ref).group().upper()
    for name, unit, prefixes in VALUE_CATEGORIES:
        if ref_prefix in prefixes:
            return category or name, unit
    return category, ''


def bom_sort_key(category, value, package, ref):
    """
    Sort key of a BOM row. ref is the first reference of the row.
    Rows without a category go last, values that are not numbers (e.g. "NC")
    go after the numeric ones of the same category.
    """
    category, unit = _category_and_unit(category, ref)
    number = parse_value(value, unit) if unit else None
    value_key = (0,) + number if number else (1, 0, 0)
    return (not category, category, unit, value_key, natural_key(value),
            natural_key(package), natural_key(ref))
