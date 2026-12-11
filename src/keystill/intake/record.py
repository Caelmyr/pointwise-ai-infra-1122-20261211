"""Validate exact bounded logits, embeddings, and distribution rights."""

from ..vault import Invalid, integer, slug

MAX_ITEMS = 4096
MAX_WIDTH = 12
MAX_PIECES = 256
MAX_OWNERS = 24
LOGIT_MIN = -16
LOGIT_MAX = 16
COORD_MAX = 100_000


def layout(width, owners):
    width = integer(width, 'width', 1, MAX_WIDTH)
    if not isinstance(owners, dict) or not 1 <= len(owners) <= MAX_OWNERS:
        raise Invalid(f'owners needs between 1 and {MAX_OWNERS} declarations')
    for name, right in owners.items():
        slug(name, 'owner')
        if right not in ('portable', 'terminal'):
            raise Invalid('owner right must be portable or terminal')
    return dict(width=width, owners=owners)


def candidate(value, setup):
    if not isinstance(value, dict) or set(value) != {'key', 'owner', 'score', 'vector'}:
        raise Invalid('candidate requires key, owner, score and vector')
    key = slug(value['key'], 'candidate key')
    owner = slug(value['owner'], 'owner')
    if owner not in setup['owners']:
        raise Invalid(f'unknown owner {owner}')
    score = integer(value['score'], 'score', LOGIT_MIN, LOGIT_MAX)
    coords = value['vector']
    if not isinstance(coords, list) or len(coords) != setup['width']:
        raise Invalid('vector has wrong width')
    coords = [integer(coordinate, 'coordinate', -COORD_MAX, COORD_MAX) for coordinate in coords]
    return dict(key=key, owner=owner, score=score, vector=coords)
