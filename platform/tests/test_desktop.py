import sqlite3
from pathlib import Path

import desktop


def test_desktop_data_directory_uses_local_user_directory(monkeypatch, tmp_path):
    monkeypatch.delenv("HAIER_PLATFORM_DATA", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert desktop.data_directory() == tmp_path / "YanjiWorkbench" / "data"


def test_backup_preserves_existing_database(tmp_path):
    db = tmp_path / "workspace.sqlite"
    with sqlite3.connect(db) as connection:
        connection.execute("create table records(value text)")
        connection.execute("insert into records values ('preserved')")
    desktop.backup_database(tmp_path)
    backup, = (tmp_path / "backups").glob("desktop-start-*.sqlite")
    with sqlite3.connect(backup) as connection:
        assert connection.execute("select value from records").fetchone() == ("preserved",)
    assert db.exists()


def test_instance_identity_depends_on_data_directory(tmp_path):
    assert desktop.identity(tmp_path / "one") == desktop.identity(Path(tmp_path / "one"))
    assert desktop.identity(tmp_path / "one") != desktop.identity(tmp_path / "two")


def test_saved_data_directory_persists_and_overrides_default(monkeypatch, tmp_path):
    monkeypatch.delenv("HAIER_PLATFORM_DATA", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    custom = tmp_path / "D_drive" / "YanjiData"
    saved = desktop.save_data_dir(custom)
    assert saved == custom.resolve()
    assert desktop.data_directory() == custom.resolve()
    assert desktop.resolve_icon_path() is not None
