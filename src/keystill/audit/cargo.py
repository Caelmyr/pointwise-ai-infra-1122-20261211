"""Compare what was actually issued and the local reader's receipt history."""

from ..dispatch import bundle, state, validate
from ..intake import snapshot
from ..lookup import current
from ..revoke import chain
from ..vault import Invalid


def verify_delivery(vault, name):
    archive = bundle(vault, name)
    validate(archive)
    try:
        material = snapshot(vault, name)
    except Invalid:
        return dict(pool=name, verified=True, matches_origin=None, seal=archive['seal'])
    same = material['basis'] is not None and material['basis'] == archive['basis']
    return dict(pool=name, verified=True, matches_origin=same, seal=archive['seal'])


def verify_reader(vault, name):
    evidence = verify_delivery(vault, name)
    continuity = chain(vault, name)
    return dict(pool=name, delivery=evidence, continuity=continuity,
                intact=evidence['matches_origin'] is not False and continuity['intact'])


def compare(vault, left_name, right_name):
    left = current(vault, left_name)
    right = current(vault, right_name)
    if len(left['moments']) != len(right['moments']):
        raise Invalid('reader dimensions differ')
    sides = [dict(pool=surface['pool'], state=surface['status'], kind=surface['mode'], mass=surface['mass'],
                  hash=surface['seal'], current=surface['vector']) for surface in (left, right)]
    return dict(readers=sides, same_output=left['vector'] == right['vector'],
                same_archived_material=left['seal'] == right['seal'], same_current_mass=left['mass'] == right['mass'])


def receive_limits(vault, name):
    document = state(vault, name)
    provenance = document['package']
    if provenance['mode'] == 'final':
        return dict(pool=name, mode=provenance['mode'], held=0, exact_receipts=0, available=provenance['count'])
    settled = len(document['transactions'])
    return dict(pool=name, mode=provenance['mode'], held=len(provenance['entries']) - len(document['active']),
                exact_receipts=settled, available=len(document['active']))


def inspect_receiver(vault, name, seal):
    """Separate a mistaken dispatch identity from local read changes."""
    archive = bundle(vault, name)
    verify_delivery(vault, name)
    if archive['seal'] != seal:
        return dict(pool=name, received=archive['seal'], expected=seal, same_delivery=False)
    visible = current(vault, name)
    continuity = chain(vault, name)
    return dict(pool=name, received=archive['seal'], expected=seal, same_delivery=True,
                intact=continuity['intact'], changed=bool(visible['retired']), current=visible['status'],
                original_count=archive['count'], visible_count=visible['count'], receipts=continuity['receipts'])


def comparable_dispatch(vault, name, other):
    """Report when two pool archives use an equal mathematical summary."""
    a, b = (validate(bundle(vault, label)) for label in (name, other))
    metrics = ('width', 'count', 'mass', 'moments', 'vector')
    differences = [metric for metric in metrics if a[metric] != b[metric]]
    return dict(first=a['seal'], second=b['seal'], same_profile=a['mode'] == b['mode'],
                same_basis=a['basis'] == b['basis'], differences=differences)
