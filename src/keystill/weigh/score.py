"""Represent scores without interpreting binary floats or batch-local scales."""

from fractions import Fraction
from ..intake import snapshot
from ..vault import Invalid

SCALE = 1 << 16


def wire(value):
    exact = Fraction(value)
    return f'{exact.numerator}/{exact.denominator}'


def scalars(entries, width):
    mass = 0
    sum_vector = [0] * width
    for candidate in entries:
        weight = 1 << (candidate['score'] + 16)
        mass += weight
        for index, value in enumerate(candidate['vector']):
            sum_vector[index] += weight * value
    return mass, sum_vector


def combine(entries, width):
    """Weighted mean of the live candidates.

    The vector is the unique weight-weighted average over the complete set of
    valid material; physical piece boundaries, arrival order and re-sharding
    never enter the result.
    """
    mass, numerator = scalars(list(entries.values()), width)
    if not mass:
        return mass, numerator, None
    vector = [wire(Fraction(value, mass)) for value in numerator]
    return mass, numerator, vector


def pool_report(vault, name):
    pool = snapshot(vault, name)
    if pool['basis'] is None:
        raise Invalid('freeze the pool before previewing it')
    entries = pool['candidates']
    mass, numerator, vector = combine(entries, pool['layout']['width'])
    return dict(pool=name, basis=pool['basis'], keys=sorted(entries), mass=wire(Fraction(mass, SCALE)),
                moments=[wire(Fraction(number, SCALE)) for number in numerator], vector=vector)
