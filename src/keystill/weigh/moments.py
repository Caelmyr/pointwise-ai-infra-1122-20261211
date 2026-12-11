"""Numeric workbench reads per piece and bounded score partitions."""

from fractions import Fraction
from ..intake import snapshot
from ..vault import Invalid
from .score import SCALE, scalars, wire


def inspect_piece(vault, name, piece):
    pool = snapshot(vault, name)
    evidence = pool['pieces'].get(piece)
    if evidence is None:
        raise Invalid('unknown piece in pool')
    keys = sorted({key for key, _ in evidence['added']})
    local, moments = scalars((pool['candidates'][key] for key in keys), pool['layout']['width'])
    if local:
        estimates = [wire(Fraction(value, local)) for value in moments]
    else:
        estimates = None
    return dict(pool=name, piece=piece, keys=keys, added_claims=len(evidence['added']),
                local_mass=wire(Fraction(local, SCALE)), local_vector=estimates)


def mass_check(vault, name):
    pool = snapshot(vault, name)
    width = pool['layout']['width']
    mass, moments = scalars(pool['candidates'].values(), width)
    keys = set()
    repeat = 0
    for part in pool['pieces'].values():
        for key, _ in part['added']:
            if key in keys:
                repeat += 1
            keys.add(key)
    return dict(pool=name, basis=pool['basis'], components=len(moments), repeated_keys=repeat,
                complete=keys == pool['candidates'].keys(), scaled_mass=mass, binary_scale=SCALE)


def owner_report(vault, name, owner):
    pool = snapshot(vault, name)
    if owner not in pool['layout']['owners']:
        raise Invalid('unknown owner in this pool')
    width = pool['layout']['width']
    owned = []
    shared = []
    exclusive = []
    for key, owners in pool['support'].items():
        if owner in owners:
            row = pool['candidates'][key]
            owned.append(row)
            if len(owners) == 1:
                exclusive.append(row)
            else:
                shared.append(row)
    groups = {}
    for tag, rows in [('all', owned), ('exclusive', exclusive), ('shared', shared)]:
        mass, sums = scalars(rows, width)
        groups[tag] = dict(keys=sorted(row['key'] for row in rows), count=len(rows),
                           mass=wire(Fraction(mass, SCALE)), moments=[wire(Fraction(n, SCALE)) for n in sums])
    return dict(pool=name, owner=owner, groups=groups, basis=pool['basis'])


def score_ceiling(vault, name):
    pool = snapshot(vault, name)
    values = [candidate['score'] for candidate in pool['candidates'].values()]
    if not values:
        return dict(pool=name, minimum=None, maximum=None, boundary_keys=[])
    top = max(values)
    boundary = sorted(key for key, row in pool['candidates'].items() if row['score'] == top)
    return dict(pool=name, minimum=min(values), maximum=top, boundary_keys=boundary)
