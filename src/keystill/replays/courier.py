"""Trace named exports through isolated readers and re-delivery exercises."""

from pathlib import Path
from tempfile import TemporaryDirectory

from .. import dispatch, lookup, revoke
from ..audit import inspect_receiver
from ..vault import Invalid, Vault, integer
from .scenario import put, row


def cohort(vault, name, count=2):
    count = integer(count, 'receivers', 1, 8)
    owners = {'south': 'portable', 'island': 'portable'}
    rows = [row('island-glass', 'island', 0, 4, 0), row('south-weights', 'south', 0, 0, 0)]
    put(vault, name, {'postal': rows}, owners)
    dispatch.issue(vault, name, 'portable')
    shipment = dispatch.export(vault, name)
    receipts = []
    with TemporaryDirectory(prefix='keystill-courier-') as directory:
        for index in range(count):
            home = Path(directory) / f'receiver-{index}'
            desk = Vault(home)
            dispatch.load_package(desk, name, shipment)
            before = lookup.score(desk, name, [1, 0])
            if index % 2 == 0:
                note = dict(seal=shipment['seal'], owner='island', operation='local-bulletin')
                receipt = revoke.apply_notice(desk, name, note)
            else:
                receipt = None
            reopened = Vault(home)
            dispatch.load_package(reopened, name, shipment)
            proof = inspect_receiver(reopened, name, shipment['seal'])
            after = lookup.score(reopened, name, [1, 0])
            receipts.append(dict(receiver=index, before=before['score'], after=after['score'],
                                 receipt=receipt['receipt'] if receipt else None, check=proof))
    return dict(issued=shipment['seal'], count=count, receipts=receipts)


def run_notices(vault, name, changes, direction):
    """Apply a recorded runbook to a local reader and show each real score."""
    if not isinstance(changes, list) or len(changes) > 24:
        raise Invalid('notice log needs at most 24 entries')
    initial = lookup.score(vault, name, direction)
    states = []
    for notice in changes:
        accepted = revoke.apply_notice(vault, name, notice)
        score = lookup.score(vault, name, direction)
        states.append(dict(serial=accepted['serial'], receipt=accepted['receipt'], visible=score['score'],
                           status=score['status']))
    return dict(pool=name, initial=initial['score'], status=initial['status'], received=states)


def operator_review(vault, name, expected):
    """Retrieve matching receipt IDs from a shift checklist in checklist order."""
    if not isinstance(expected, list) or len(expected) > 100:
        raise Invalid('checklist needs at most 100 receipt IDs')
    if any(not isinstance(value, str) for value in expected):
        raise Invalid('checklist entries must be receipt IDs')
    current = revoke.history(vault, name)
    observed = {row['operation']: row for row in current}
    matched = []
    missing = []
    for operation in expected:
        row = observed.get(operation)
        if row is None:
            missing.append(operation)
        else:
            matched.append(dict(operation=operation, serial=row['serial'], digest=row['receipt']))
    return dict(pool=name, seal=dispatch.bundle(vault, name)['seal'], matched=matched, missing=missing,
                other=sorted(observed.keys() - set(expected)))
