"""Terminal material is available only to the final release profile."""

from fractions import Fraction
from ..intake import snapshot
from ..vault import Invalid, fingerprint
from ..weigh import combine, wire


def components(pool, mode):
    registry = pool['layout']['owners']
    chosen = {key: [owner for owner in sources if mode == 'final' or registry[owner] == 'portable']
              for key, sources in pool['support'].items()}
    support = {key: value for key, value in chosen.items() if value}
    entries = {key: pool['candidates'][key] for key in support}
    return entries, support


def release_record(pool, mode):
    if not pool['basis']:
        raise Invalid('freeze the pool before publishing')
    if mode not in ('final', 'portable'):
        raise Invalid('unknown package mode')
    entries, support = components(pool, mode)
    width = pool['layout']['width']
    groups = [[key for key, owner in piece['added'] if owner in support.get(key, [])]
              for piece in pool['pieces'].values()]
    mass, moments, vector = combine(entries, width, groups)
    if not mass:
        raise Invalid('package contains no eligible material')
    package = dict(pool=pool['pool'], basis=pool['basis'], mode=mode, width=width,
                   count=len(entries), mass=mass, moments=moments, vector=vector)
    if mode == 'portable':
        package.update(entries=entries, support=support)
    package['seal'] = fingerprint(package)
    return package


def issue(vault, name, mode='final'):
    pool = snapshot(vault, name)
    package = release_record(pool, mode)
    active = sorted(package.get('entries', []))
    initial = dict(package=package, active=active, retired=[], transactions={})
    with vault.edit('readers', name, create=initial) as reader:
        if reader['package']['seal'] != package['seal']:
            raise Invalid('this pool already has a different published package')
        return dict(package)


def state(vault, name):
    return vault.fetch('readers', name)


def bundle(vault, name):
    return state(vault, name)['package']
