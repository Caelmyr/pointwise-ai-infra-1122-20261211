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


def combine(entries, width, groups):
    mass, numerator = scalars(entries.values(), width)
    if not mass:
        return mass, numerator, None
    pieces = []
    for keys in groups:
        portion, subtotal = scalars((entries[key] for key in sorted(set(keys) & entries.keys())), width)
        if portion:
            pieces.append([Fraction(value, portion) for value in subtotal])
    if len(pieces) <= 1:
        vector = [wire(Fraction(value, mass)) for value in numerator]
    else:
        vector = [wire(sum(coordinates) / len(pieces)) for coordinates in zip(*pieces, strict=True)]
    return mass, numerator, vector


def pool_report(vault, name):
    pool = snapshot(vault, name)
    if pool['basis'] is None:
        raise Invalid('freeze the pool before previewing it')
    entries = pool['candidates']
    groups = [[key for key, _ in piece['added']] for piece in pool['pieces'].values()]
    mass, numerator, vector = combine(entries, pool['layout']['width'], groups)
    return dict(pool=name, basis=pool['basis'], keys=sorted(entries), mass=wire(Fraction(mass, SCALE)),
                moments=[wire(Fraction(number, SCALE)) for number in numerator], vector=vector)
