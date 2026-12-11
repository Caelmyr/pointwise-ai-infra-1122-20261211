"""Durable atomic documents keyed by pool or delivery, with per-document writers."""

from contextlib import contextmanager
from copy import deepcopy
from hashlib import sha256
import fcntl
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
import threading


class Invalid(ValueError):
    """An invalid operation or a refused request."""


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def fingerprint(value):
    return sha256(canonical(value).encode()).hexdigest()


def slug(value, field):
    if not isinstance(value, str) or not value or len(value) > 48 or any(
            not (character.isascii() and (character.isalnum() or character in '-_')) for character in value):
        raise Invalid(f'{field} must be a short identifier')
    return value


def integer(value, field, lower, upper):
    if type(value) is not int or not lower <= value <= upper:
        raise Invalid(f'{field} must be an integer between {lower} and {upper}')
    return value


class Vault:
    def __init__(self, root):
        self.root = Path(root)

    def path(self, namespace, label):
        folder = self.root / slug(namespace, 'document group')
        return folder / f'{slug(label, "document name")}.json'

    def fetch(self, namespace, label):
        path = self.path(namespace, label)
        try:
            return json.loads(path.read_text(encoding='utf-8'))
        except FileNotFoundError as exc:
            raise Invalid(f'unknown {namespace} {label}') from exc

    def _write(self, path, document):
        temporary = None
        try:
            with NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, prefix='.save-', delete=False) as out:
                temporary = Path(out.name)
                out.write(canonical(document) + '\n')
                out.flush()
                os.fsync(out.fileno())
            os.replace(temporary, path)
            folder = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(folder)
            finally:
                os.close(folder)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    @contextmanager
    def edit(self, namespace, label, create=None):
        path = self.path(namespace, label)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.with_suffix('.lock').open('ab') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if path.exists():
                current = self.fetch(namespace, label)
                original = canonical(current)
            elif create is not None:
                current = deepcopy(create)
                original = None
            else:
                raise Invalid(f'unknown {namespace} {label}')
            yield current
            if original != canonical(current):
                self._write(path, current)

    def names(self, namespace):
        folder = self.root / slug(namespace, 'document group')
        return sorted(file.stem for file in folder.glob('*.json'))


class MemoryVault:
    """Atomic temporary workbench used for isolated calculations."""

    def __init__(self):
        self.documents = {}
        self.lock = threading.RLock()

    def fetch(self, namespace, label):
        with self.lock:
            try:
                return deepcopy(self.documents[namespace, label])
            except KeyError as exc:
                raise Invalid(f'unknown {namespace} {label}') from exc

    @contextmanager
    def edit(self, namespace, label, create=None):
        with self.lock:
            if (namespace, label) in self.documents:
                document = self.fetch(namespace, label)
            elif create is not None:
                document = deepcopy(create)
            else:
                raise Invalid(f'unknown {namespace} {label}')
            yield document
            self.documents[namespace, label] = deepcopy(document)

    def names(self, namespace):
        with self.lock:
            return sorted(name for group, name in self.documents if group == namespace)
