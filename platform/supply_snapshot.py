"""Short SQLite online backup, followed by reads from a disposable consistent view."""
from __future__ import annotations

import copy
import sqlite3
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from storage import Store
from supply_store import SupplyStore


@contextmanager
def frozen_supply(store: Store, supply: SupplyStore) -> Iterator[tuple[Store, SupplyStore]]:
    # Do not initialize Store/SupplyStore again: their constructors apply migrations.
    with tempfile.TemporaryDirectory(prefix="yanji-snapshot-") as folder:
        path = Path(folder) / "snapshot.sqlite"
        with store.connection() as source:
            destination = sqlite3.connect(path)
            try:
                source.backup(destination)
            finally:
                destination.close()
        view = copy.copy(store)
        view.db = path
        domain = copy.copy(supply)
        domain.store = view
        yield view, domain
