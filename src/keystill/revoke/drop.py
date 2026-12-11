"""Immutable withdrawal receipts and a mutable portable read position."""

from ..dispatch import state
from ..vault import Invalid, fingerprint, slug

REVISABLE_MODES = ('portable', 'sealed')


def live_keys(active, support, retired):
    """Keep every candidate that still has at least one unretired licence."""
    withdrawn = set(retired)
    return [key for key in active if any(owner not in withdrawn for owner in support[key])]


def withdraw(vault, name, owner, operation):
    owner = slug(owner, 'owner')
    operation = slug(operation, 'operation')
    with vault.edit('readers', name) as reader:
        package = reader['package']
        if package['mode'] not in REVISABLE_MODES:
            raise Invalid('final package is not independently revisable')
        existing = reader['transactions'].get(operation)
        if existing is not None:
            if existing['owner'] != owner:
                raise Invalid('operation already names a different owner')
            return existing
        support = package['support']
        if not any(owner in accepted for accepted in support.values()):
            raise Invalid('owner is not part of this portable package')
        before = reader['active']
        already = owner in reader['retired']
        if not already:
            reader['retired'].append(owner)
        active = before if already else live_keys(before, support, reader['retired'])
        reader['active'] = active
        receipt = dict(pool=name, owner=owner, operation=operation, seal=package['seal'],
                       serial=len(reader['transactions']) + 1, already=already,
                       before=before, after=active, retired=list(reader['retired']))
        receipt['receipt'] = fingerprint(receipt)
        reader['transactions'][operation] = receipt
        return receipt


def history(vault, name):
    record = state(vault, name)
    return sorted(record['transactions'].values(), key=lambda action: action['serial'])
