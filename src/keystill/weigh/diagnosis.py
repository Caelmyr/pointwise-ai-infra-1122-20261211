"""Inspect the signed contribution of a candidate before it is published."""

from fractions import Fraction
from ..intake import snapshot
from ..vault import Invalid, integer
from .score import SCALE, pool_report, scalars, wire


def profile(vault, name):
    pool = snapshot(vault, name)
    grouped = {}
    for row in pool['candidates'].values():
        exponent = row['score']
        grouped[exponent] = grouped.get(exponent, 0) + 1
    bins = []
    for score, count in sorted(grouped.items()):
        bin_mass = wire(Fraction(count * (1 << (score + 16)), SCALE))
        bins.append(dict(score=score, count=count, mass=bin_mass))
    return dict(pool=name, basis=pool['basis'], bins=bins)


def coordinate(vault, name, index):
    report = pool_report(vault, name)
    index = integer(index, 'coordinate', 0, len(report['moments']) - 1)
    chosen = report['vector']
    return dict(pool=name, basis=report['basis'], index=index, moment=report['moments'][index],
                mass=report['mass'], projection=chosen[index] if chosen is not None else None)


def contribution(vault, name, key):
    pool = snapshot(vault, name)
    row = pool['candidates'].get(key)
    if row is None:
        raise Invalid('unknown candidate in this pool')
    mass, vector = scalars([row], pool['layout']['width'])
    return dict(pool=name, key=key, basis=pool['basis'], raw=row['vector'], exponent=row['score'],
                mass=wire(Fraction(mass, SCALE)), moments=[wire(Fraction(value, SCALE)) for value in vector])


def material_balance(vault, name, low, high):
    pool = snapshot(vault, name)
    low = integer(low, 'minimum exponent', -16, 16)
    high = integer(high, 'maximum exponent', low, 16)
    selected = [row for row in pool['candidates'].values() if low <= row['score'] <= high]
    mass, vector = scalars(selected, pool['layout']['width'])
    return dict(pool=name, score_range=[low, high], keys=sorted(row['key'] for row in selected),
                mass=wire(Fraction(mass, SCALE)), moments=[wire(Fraction(value, SCALE)) for value in vector])


def compare_pools(vault, name, other):
    """Return side-by-side observations when the intake desk reproduces a case."""

    left = pool_report(vault, name)
    right = pool_report(vault, other)
    if len(left['moments']) != len(right['moments']):
        raise Invalid('comparison requires a common vector width')
    differing = []
    for index, values in enumerate(zip(left['moments'], right['moments'], strict=True)):
        before, after = values
        if before != after:
            differing.append(dict(index=index, first=before, second=after))
    return dict(first=name, second=other, common_basis=left['basis'] == right['basis'],
                same_mass=left['mass'] == right['mass'], moment_changes=differing,
                first_only=sorted(set(left['keys']) - set(right['keys'])),
                second_only=sorted(set(right['keys']) - set(left['keys'])),
                same_vector=left['vector'] == right['vector'])
