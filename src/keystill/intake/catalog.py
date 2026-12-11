"""An intake can preserve several source attestations without duplicating the key."""

from .record import MAX_ITEMS, MAX_PIECES, candidate, layout
from ..vault import Invalid, fingerprint, slug


def open_pool(vault, name, width, owners):
    configuration = layout(width, owners)
    initial = dict(pool=name, layout=configuration, pieces={}, candidates={}, support={}, basis=None)
    with vault.edit('pools', name, create=initial) as current:
        if current['layout'] != configuration:
            raise Invalid('pool already uses a different layout')
    return dict(pool=name, layout=configuration)


def content(row):
    return dict(key=row['key'], score=row['score'], vector=row['vector'])


def normal(batch, setup):
    if not isinstance(batch, list) or len(batch) > 2 * MAX_ITEMS:
        raise Invalid('piece must be a JSON array within the slot limit')
    claims = {}
    for value in batch:
        if value is None:
            continue
        row = candidate(value, setup)
        identity = row['key'], row['owner']
        if identity in claims and claims[identity] != row:
            raise Invalid('conflicting candidate inside piece')
        claims[identity] = row
    return [claims[identity] for identity in sorted(claims)]


def ingest(vault, name, piece, batch):
    piece = slug(piece, 'piece')
    with vault.edit('pools', name) as current:
        claims = normal(batch, current['layout'])
        previous = current['pieces'].get(piece)
        if previous is not None:
            if previous['digest'] != fingerprint(claims):
                raise Invalid('piece identifier reused for other content')
            return dict(previous['receipt'], repeated=True)
        additional = []
        for row in claims:
            key, owner = row['key'], row['owner']
            earlier = current['candidates'].get(key)
            if earlier is not None and earlier != content(row):
                raise Invalid(f'conflicting payload for {key}')
            if owner in current['support'].get(key, []):
                continue
            if current['basis'] is not None:
                raise Invalid('pool is frozen against new attestations')
            current['candidates'][key] = content(row)
            sources = current['support'].setdefault(key, [])
            sources.append(owner)
            sources.sort()
            additional.append([key, owner])
        if len(current['candidates']) > MAX_ITEMS or (current['basis'] is None and len(current['pieces']) >= MAX_PIECES):
            raise Invalid('pool capacity exceeded')
        result = dict(pool=name, piece=piece, claims=len(claims), admitted=len(additional), repeated=False)
        if current['basis'] is None:
            current['pieces'][piece] = dict(digest=fingerprint(claims), added=additional, receipt=result)
        return result


def snapshot(vault, name):
    return vault.fetch('pools', name)


def inspect(vault, name):
    record = snapshot(vault, name)
    return dict(pool=name, layout=record['layout'], basis=record['basis'], pieces=len(record['pieces']),
                distinct=len(record['candidates']), attestations=sum(map(len, record['support'].values())))


def freeze(vault, name):
    with vault.edit('pools', name) as current:
        current['basis'] = fingerprint([current['layout'], current['candidates'], current['support']])
        return dict(pool=name, basis=current['basis'], distinct=len(current['candidates']),
                    attestations=sum(map(len, current['support'].values())))
