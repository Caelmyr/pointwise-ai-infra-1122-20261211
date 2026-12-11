"""Find the claims behind one frozen key or a contiguous inspection page."""

from .catalog import snapshot
from ..vault import Invalid, fingerprint, integer, slug


def verify(vault, name):
    pool = snapshot(vault, name)
    sources = pool['support']
    expected = fingerprint([pool['layout'], pool['candidates'], sources])
    return dict(pool=name, recorded=pool['basis'], observed=expected, intact=pool['basis'] == expected,
                distinct=len(sources), attestations=sum(map(len, sources.values())))


def find(vault, name, key):
    key = slug(key, 'key')
    pool = snapshot(vault, name)
    row = pool['candidates'].get(key)
    if row is None:
        raise Invalid('candidate is outside this pool')
    evidence = []
    for owner in pool['support'][key]:
        submitted = [piece for piece, material in pool['pieces'].items() if [key, owner] in material['added']]
        evidence.append(dict(owner=owner, right=pool['layout']['owners'][owner], first_piece=submitted[0]))
    return dict(pool=name, candidate=row, evidence=evidence, basis=pool['basis'])


def catalogue(vault, name, after=None, limit=30):
    if after is not None:
        slug(after, 'after')
    limit = integer(limit, 'page size', 1, 100)
    pool = snapshot(vault, name)
    keys = [key for key in sorted(pool['candidates']) if after is None or key > after]
    page = keys[:limit]
    entries = [dict(pool['candidates'][key], witnesses=pool['support'][key]) for key in page]
    return dict(pool=name, basis=pool['basis'], entries=entries,
                after=page[-1] if len(keys) > limit else None)


def presence(vault, name):
    pool = snapshot(vault, name)
    owners = {owner: dict(right=right, total=0, exclusive=0, shared=0)
              for owner, right in pool['layout']['owners'].items()}
    for sources in pool['support'].values():
        for owner in sources:
            summary = owners[owner]
            summary['total'] += 1
            summary['exclusive' if len(sources) == 1 else 'shared'] += 1
    return dict(pool=name, basis=pool['basis'], owners=owners)


def delivery(vault, name, piece):
    pool = snapshot(vault, name)
    incoming = pool['pieces'].get(piece)
    if incoming is None:
        raise Invalid('unknown piece in pool')
    return dict(pool=name, piece=piece, digest=incoming['digest'], receipt=incoming['receipt'],
                admitted=[dict(key=key, owner=owner) for key, owner in incoming['added']])


def piece_rows(vault, name, start=0, limit=20):
    """List stored intake receipts and locate an anomalous physical delivery."""
    start = integer(start, 'piece offset', 0, 256)
    limit = integer(limit, 'page size', 1, 100)
    pool = snapshot(vault, name)
    pieces = sorted(pool['pieces'].items())
    page = []
    for identity, record in pieces[start:start + limit]:
        owners = {}
        for _, owner in record['added']:
            owners[owner] = owners.get(owner, 0) + 1
        page.append(dict(piece=identity, seal=record['digest'], receipt=record['receipt'],
                         owners=owners, first_key=min((key for key, _ in record['added']), default=None)))
    next_page = start + len(page) if start + len(page) < len(pieces) else None
    return dict(pool=name, basis=pool['basis'], stored=len(pieces), next=next_page, pieces=page)
