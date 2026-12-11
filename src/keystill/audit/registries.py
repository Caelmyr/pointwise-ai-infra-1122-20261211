"""Evidence a worker can give to a supervisor without opening the raw intake."""

from ..dispatch import bundle, state
from ..intake import find
from ..lookup import one
from ..revoke import fetch_range
from ..vault import Invalid, integer
from .cargo import receive_limits, verify_delivery


def inspect_sample(vault, name, key):
    package = bundle(vault, name)
    if package['mode'] == 'final':
        return dict(pool=name, key=key, relay='aggregate-only', reader=None, origin=None)
    downstream = one(vault, name, key)
    try:
        source = find(vault, name, key)
    except Invalid:
        source = None
    return dict(pool=name, key=key, relay=package['mode'], reader=downstream, origin=source,
                matches=source['candidate'] == downstream.get('material') if source and
                downstream['state'] == 'available' else None)


def briefing(vault, name):
    delivery = verify_delivery(vault, name)
    package = bundle(vault, name)
    counts = receive_limits(vault, name)
    if package['mode'] == 'final':
        disclosure = 'aggregate-only'
    elif package['mode'] == 'sealed':
        disclosure = 'sealed-joint-with-portable-witnesses'
    else:
        disclosure = 'portable-witnesses'
    return dict(pool=name, seal=package['seal'], basis=package['basis'], disclosure=disclosure,
                dimensions=package['width'], verified=delivery['verified'], counters=counts)


def receipt_summary(vault, name, start=1, count=20):
    window = fetch_range(vault, name, start, count)
    rows = []
    for record in window['events']:
        rows.append(dict(serial=record['serial'], operation=record['operation'], owner=record['owner'],
                         removed=len(record['before']) - len(record['after']), repeated_decision=record['already']))
    return dict(pool=name, seal=window['seal'], next=window['next'], rows=rows)


def releases(vault, limit=20):
    limit = integer(limit, 'package count', 1, 100)
    groups = {'final': 0, 'portable': 0, 'sealed': 0}
    report = []
    items = vault.names('readers')[:limit]
    for name in items:
        packet = state(vault, name)
        provenance = packet['package']
        groups[provenance['mode']] += 1
        report.append(dict(pool=name, basis=provenance['basis'], seal=provenance['seal'],
                           operations=len(packet['transactions']), mode=provenance['mode']))
    return dict(counts=groups, entries=report)
