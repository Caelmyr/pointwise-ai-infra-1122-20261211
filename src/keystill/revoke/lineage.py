"""Verify explicit receipt continuity for a reader during shift review."""

from ..dispatch import state
from ..vault import fingerprint, integer


def chain(vault, name):
    reader = state(vault, name)
    package = reader['package']
    previous = sorted(package.get('entries', []))
    retired = []
    failures = []
    transactions = sorted(reader['transactions'].items(), key=lambda item: item[1]['serial'])
    for serial, (operation, record) in enumerate(transactions, 1):
        if record['owner'] not in retired:
            retired.append(record['owner'])
        body = {key: value for key, value in record.items() if key != 'receipt'}
        if (record['serial'] != serial or record['operation'] != operation or record['seal'] != package['seal']
                or previous != record['before'] or not set(record['after']) <= set(previous)
                or record['retired'] != retired or fingerprint(body) != record['receipt']):
            failures.append(operation)
        previous = record['after']
    valid_terminal = previous == reader['active'] and retired == reader['retired']
    return dict(pool=name, receipts=len(transactions), fingerprint=package['seal'], invalid=failures,
                head_matches=valid_terminal, intact=valid_terminal and not failures)


def changes(vault, name, after=0):
    after = integer(after, 'start after serial', 0, 1_000_000)
    reader = state(vault, name)
    notices = []
    for state_change in sorted(reader['transactions'].values(), key=lambda row: row['serial']):
        if state_change['serial'] <= after:
            continue
        removed = sorted(set(state_change['before']) - set(state_change['after']))
        notices.append(dict(serial=state_change['serial'], owner=state_change['owner'], removed=removed,
                            already=state_change['already'], receipt=state_change['receipt']))
    return dict(pool=name, after=after, notices=notices)


def head(vault, name):
    document = state(vault, name)
    events = list(document['transactions'].values())
    latest = max(events, key=lambda row: row['serial'], default=None)
    return dict(pool=name, seal=document['package']['seal'], last_receipt=latest['receipt'] if latest else None,
                last_serial=latest['serial'] if latest else 0, active=len(document['active']),
                withdrawals=len(document['retired']))


def timeline(vault, name, owner):
    """List receipts for a source in the original handoff, in commit order."""
    from .custody import view

    source = view(vault, name, owner)
    reader = state(vault, name)
    events = sorted((row for row in reader['transactions'].values() if row['owner'] == owner),
                    key=lambda row: row['serial'])
    return dict(pool=name, owner=owner, seal=source['seal'], events=events, retired=source['retired'])


def review_interval(vault, name, after=0, through=100):
    """Summarize source actions and affected keys for a bounded handover interval."""
    after = integer(after, 'start after serial', 0, 1_000_000)
    through = integer(through, 'end serial', after, 1_000_000)
    report = changes(vault, name, after)
    selected = [row for row in report['notices'] if row['serial'] <= through]
    sources = {}
    for row in selected:
        owner = sources.setdefault(row['owner'], dict(commits=0, repeated_with_new_id=0))
        owner['commits'] += 1
        if row['already']:
            owner['repeated_with_new_id'] += 1
    removed = sorted({key for row in selected for key in row['removed']})
    return dict(pool=name, after=after, through=through, actions=len(selected), removed=removed,
                owners=sources, last=selected[-1]['receipt'] if selected else None)
