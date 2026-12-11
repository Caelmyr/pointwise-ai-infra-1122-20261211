"""Small complete handoffs used by a shift operator to check a fresh workbench."""

from tempfile import TemporaryDirectory

from .. import audit, dispatch, intake, lookup, revoke
from ..vault import Vault


def row(key, owner, score, *vector):
    return dict(key=key, owner=owner, score=score, vector=list(vector))


def put(vault, name, pieces, owners, width=2):
    intake.open_pool(vault, name, width, owners)
    for label, rows in pieces.items():
        intake.ingest(vault, name, label, rows)
    return intake.freeze(vault, name)


def demo(vault, name):
    owners = {'north': 'portable', 'east': 'portable', 'shared': 'terminal'}
    rows = [row('glass', 'north', 0, 4, 0), row('paper', 'east', 0, 0, 4),
            row('clay', 'shared', 1, 2, 2)]
    frozen = put(vault, name, {'room-a': rows}, owners)
    package = dispatch.issue(vault, name, 'final')
    targets = [{'name': 'east', 'direction': [0, 1]}, {'name': 'sum', 'direction': [1, 1]}]
    return dict(frozen=frozen, delivered=package['seal'], visible=lookup.current(vault, name),
                ranked=lookup.rank(vault, name, targets), checked=audit.verify_delivery(vault, name))


def rehearse(vault, name):
    owners = {'red': 'portable', 'blue': 'portable'}
    rows = [row('display', 'red', 0, 4, 2), row('control', 'blue', 0, 0, 0)]
    put(vault, name, {'table': rows}, owners)
    dispatch.issue(vault, name, 'portable')
    transfer = dispatch.export(vault, name)
    with TemporaryDirectory(prefix='key-reader-') as directory:
        receiver = Vault(directory)
        arrival = dispatch.load_package(receiver, name, transfer)
        before = lookup.score(receiver, name, [1, 0])
        notice = dict(seal=transfer['seal'], operation='gallery-change', owner='red')
        receipt = revoke.apply_notice(receiver, name, notice)
        reopened = Vault(directory)
        after = lookup.score(reopened, name, [1, 0])
        repeated = revoke.apply_notice(reopened, name, notice)
        check = audit.verify_reader(reopened, name)
    return dict(delivery=arrival, before=before, receipt=receipt, after=after,
                repeat_equal=repeated == receipt, check=check)
