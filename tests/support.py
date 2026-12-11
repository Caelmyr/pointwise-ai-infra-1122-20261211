"""Reusable small, valid service inputs."""

from keystill import dispatch, intake
from keystill.vault import MemoryVault

OWNERS = {'red': 'portable', 'blue': 'portable', 'guest': 'terminal'}


def point(key, owner, score, *values):
    return {'key': key, 'owner': owner, 'score': score, 'vector': list(values)}


def pool(rows=(), *, vault=None, name='objects', width=1, owners=None, freeze=True):
    vault = vault if vault is not None else MemoryVault()
    intake.open_pool(vault, name, width, OWNERS if owners is None else owners)
    for label, batch in rows:
        intake.ingest(vault, name, label, batch)
    if freeze:
        intake.freeze(vault, name)
    return vault


def sample(*, name='objects', vault=None, mode=None):
    rows = [('sheet', [point('a', 'red', 0, 2), point('b', 'blue', 0, 0),
                       point('c', 'guest', 1, 5)])]
    vault = pool(rows, vault=vault, name=name)
    if mode:
        dispatch.issue(vault, name, mode)
    return vault
