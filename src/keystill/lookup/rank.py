"""The live reader ranks downstream queries using its actual package head."""

from fractions import Fraction
from ..vault import Invalid, integer, slug
from ..weigh import wire
from .query import current


def query_rows(items, width):
    if not isinstance(items, list) or len(items) > 4096:
        raise Invalid('request needs a list of at most 4096 targets')
    entries = {}
    for target in items:
        if not isinstance(target, dict) or set(target) != {'name', 'direction'}:
            raise Invalid('each target needs name and direction')
        name = slug(target['name'], 'target')
        raw = target['direction']
        if not isinstance(raw, list) or len(raw) != width:
            raise Invalid('target direction has wrong width')
        values = [integer(value, 'direction coordinate', -100_000, 100_000) for value in raw]
        if name in entries and entries[name] != values:
            raise Invalid('target has inconsistent directions in the request')
        entries[name] = values
    return entries


def rank(vault, name, items, limit=10):
    state = current(vault, name)
    width = len(state['moments'])
    limit = integer(limit, 'result count', 1, 100)
    entries = query_rows(items, width)
    if state['status'] == 'empty':
        return dict(pool=name, seal=state['seal'], status='empty', requested=len(entries), hits=[])
    coefficients = list(map(Fraction, state['vector']))
    scored = [(sum(x * y for x, y in zip(coefficients, direction, strict=True)), tag)
              for tag, direction in entries.items()]
    scored.sort(key=lambda row: (-row[0], row[1]))
    hits = [dict(target=tag, score=wire(value)) for value, tag in scored[:limit]]
    return dict(pool=name, seal=state['seal'], status='ready', requested=len(entries), hits=hits)


def threshold(vault, name, items, floor):
    if not isinstance(floor, str) or len(floor) > 80:
        raise Invalid('expected a short rational threshold')
    try:
        cutoff = Fraction(floor)
    except (ValueError, ZeroDivisionError) as exc:
        raise Invalid('threshold is not a valid rational') from exc
    state = current(vault, name)
    entries = query_rows(items, len(state['moments']))
    accepted = []
    if state['status'] == 'ready':
        vector = list(map(Fraction, state['vector']))
        for tag, direction in sorted(entries.items()):
            strength = sum(left * right for left, right in zip(vector, direction, strict=True))
            if strength >= cutoff:
                accepted.append(dict(target=tag, score=wire(strength)))
    return dict(pool=name, minimum=wire(cutoff), tested=len(entries), seal=state['seal'], hits=accepted)


def compare_targets(vault, name, first, second):
    """Explain the visible score difference of two targets using the live readout."""
    scope = current(vault, name)
    width = len(scope['moments'])
    targets = query_rows([dict(name='first', direction=first), dict(name='second', direction=second)], width)
    if scope['status'] == 'empty':
        return dict(pool=name, seal=scope['seal'], status='empty', first=None, second=None,
                    margin=None, coordinates=[])
    coefficients = list(map(Fraction, scope['vector']))
    first_parts = [value * axis for value, axis in zip(coefficients, targets['first'], strict=True)]
    second_parts = [value * axis for value, axis in zip(coefficients, targets['second'], strict=True)]
    coordinates = []
    for index, (left, right) in enumerate(zip(first_parts, second_parts, strict=True)):
        if left != right:
            coordinates.append(dict(index=index, margin=wire(left - right)))
    return dict(pool=name, seal=scope['seal'], status='ready', first=wire(sum(first_parts)),
                second=wire(sum(second_parts)), margin=wire(sum(first_parts) - sum(second_parts)),
                coordinates=coordinates)
