"""Withdrawal identity and a reader-side history window."""

from ..dispatch import bundle, state
from ..vault import Invalid, fingerprint, integer, slug
from .drop import REVISABLE_MODES


def receipt(vault, name, operation):
    operation = slug(operation, 'operation')
    reader = state(vault, name)
    record = reader['transactions'].get(operation)
    if record is None:
        raise Invalid('unknown withdrawal receipt')
    return record


def fetch_range(vault, name, start=1, count=20):
    start = integer(start, 'first receipt', 1, 1_000_000)
    count = integer(count, 'page size', 1, 100)
    document = state(vault, name)
    events = sorted((row for row in document['transactions'].values() if row['serial'] >= start),
                    key=lambda row: row['serial'])
    more = events[count]['serial'] if len(events) > count else None
    return dict(pool=name, seal=document['package']['seal'], first=start, next=more, events=events[:count])


def view(vault, name, owner):
    reader = state(vault, name)
    package = reader['package']
    if package['mode'] not in REVISABLE_MODES:
        raise Invalid('final package carries no individual source evidence')
    keys = sorted(key for key, sources in package['support'].items() if owner in sources)
    if not keys:
        raise Invalid('no material from this owner in the package')
    records = [row for row in reader['transactions'].values() if row['owner'] == owner]
    first = min((row['serial'] for row in records), default=None)
    return dict(pool=name, owner=owner, seal=package['seal'], keys=keys, first_notice=first,
                retired=owner in reader['retired'], live_keys=sorted(set(keys) & set(reader['active'])))


def check(vault, name, operation):
    record = receipt(vault, name, operation)
    visible = {key: value for key, value in record.items() if key != 'receipt'}
    return dict(pool=name, operation=operation, seal=record['seal'], fingerprint_matches=
                record['receipt'] == fingerprint(visible), decision_matches=record['seal'] == bundle(vault, name)['seal'])


def pending(vault, name):
    reader = state(vault, name)
    pack = reader['package']
    if pack['mode'] not in REVISABLE_MODES or not pack['support']:
        return dict(pool=name, seal=pack['seal'], revocable=False, owners=[])
    current = set(reader['active'])
    remaining = {}
    for key, support in pack['support'].items():
        for owner in support:
            if owner not in reader['retired']:
                tallies = remaining.setdefault(owner, {'served': 0, 'archived': 0})
                tallies['served' if key in current else 'archived'] += 1
    owners = [dict(remaining[owner], owner=owner) for owner in sorted(remaining)]
    return dict(pool=name, seal=pack['seal'], revocable=True, owners=owners)


def apply_notice(vault, name, notice):
    from .drop import withdraw

    if not isinstance(notice, dict) or set(notice) != {'owner', 'operation', 'seal'}:
        raise Invalid('notice requires owner, operation and published seal')
    current = bundle(vault, name)
    if notice['seal'] != current['seal']:
        raise Invalid('notice identifies a different package')
    return withdraw(vault, name, notice['owner'], notice['operation'])
