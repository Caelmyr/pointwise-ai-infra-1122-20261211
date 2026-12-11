"""Reader-facing views for extant packet material."""

from ..dispatch import state
from ..revoke.drop import REVISABLE_MODES
from ..vault import Invalid, integer
from .query import current


def parcel(vault, name, after=None, limit=30):
    limit = integer(limit, 'page size', 1, 100)
    document = state(vault, name)
    package = document['package']
    if package['mode'] not in REVISABLE_MODES:
        raise Invalid('the final packet contains no individual material')
    removed = set(document['retired'])
    remaining = [key for key in document['active'] if after is None or key > after]
    rows = []
    for key in remaining[:limit]:
        sources = sorted(set(package['support'][key]) - removed)
        rows.append(dict(package['entries'][key], support=sources))
    following = rows[-1]['key'] if len(remaining) > limit else None
    return dict(pool=name, seal=package['seal'], rows=rows, following=following)


def one(vault, name, key):
    document = state(vault, name)
    package = document['package']
    if package['mode'] not in REVISABLE_MODES:
        raise Invalid('the final packet contains no individual material')
    material = package['entries'].get(key)
    if material is None:
        return dict(pool=name, key=key, seal=package['seal'], state='unknown')
    if key in document['active']:
        sources = sorted(set(package['support'][key]) - set(document['retired']))
        return dict(pool=name, key=key, seal=package['seal'], state='available', material=material, witnesses=sources)
    return dict(pool=name, key=key, seal=package['seal'], state='withdrawn')


def read_change(vault, name):
    now = current(vault, name)
    archive = state(vault, name)['package']
    return dict(pool=name, seal=now['seal'], latest=now['vector'], delivered=archive['vector'],
                state=now['status'], retired=len(now['retired']), original_keys=archive['count'], current_keys=now['count'])


def owner_visibility(vault, name, key):
    document = state(vault, name)
    package = document['package']
    if package['mode'] not in REVISABLE_MODES:
        raise Invalid('this reader was supplied an aggregate')
    original = package['support'].get(key)
    if original is None:
        raise Invalid('candidate was never carried by this reader')
    absent = [owner for owner in original if owner in document['retired']]
    present = [owner for owner in original if owner not in document['retired']]
    return dict(pool=name, key=key, seal=package['seal'], originally=original,
                present=present, withdrawn=absent, serving=key in document['active'])


def limits(vault, name):
    status = current(vault, name)
    from fractions import Fraction

    values = [Fraction(coordinate) for coordinate in status['vector'] or []]
    spread = max(values) - min(values) if values else None
    from ..weigh import wire

    return dict(pool=name, status=status['status'], dimensions=len(status['moments']),
                minimum=wire(min(values)) if values else None, maximum=wire(max(values)) if values else None,
                spread=wire(spread) if values else None)
