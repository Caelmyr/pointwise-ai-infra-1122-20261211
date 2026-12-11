"""Keep the reader's current evidence separate from the issued archive."""

from fractions import Fraction
from ..dispatch import state
from ..vault import Invalid, integer
from ..weigh import scalars, wire

SCALE = 1 << 16


def normalized(mass, sums):
    """Rational weighted mean of the currently licensed material."""
    return [wire(Fraction(coordinate, mass)) for coordinate in sums]


def current(vault, name):
    reader = state(vault, name)
    package = reader['package']
    mode = package['mode']
    if mode == 'final':
        status = 'ready'
        count = package['count']
        vector = package['vector']
        mass = package['mass']
        moments = package['moments']
    elif mode == 'sealed' and not reader['retired']:
        # The automatic commitment: query the sealed joint vector, which also
        # contains terminal contributions that never left as raw entries.
        status = 'ready'
        count = package['count']
        vector = package['vector']
        mass = package['mass']
        moments = package['moments']
    else:
        active = reader['active']
        count = len(active)
        mass, moments = scalars((package['entries'][key] for key in active), package['width'])
        status = 'ready' if mass else 'empty'
        vector = normalized(mass, moments) if mass else None
    return dict(pool=name, seal=package['seal'], mode=mode, status=status, count=count,
                vector=vector, mass=wire(Fraction(mass, SCALE)),
                moments=[wire(Fraction(value, SCALE)) for value in moments], active=reader['active'],
                retired=reader['retired'])


def score(vault, name, direction):
    result = current(vault, name)
    if result['status'] != 'ready':
        return dict(pool=name, seal=result['seal'], status='empty', score=None)
    if not isinstance(direction, list) or len(direction) != len(result['vector']):
        raise Invalid('query direction has wrong width')
    direction = [integer(item, 'direction', -100_000, 100_000) for item in direction]
    value = sum(Fraction(weight) * item for weight, item in zip(result['vector'], direction, strict=True))
    return dict(pool=name, seal=result['seal'], status='ready', score=wire(value), direction=direction)
