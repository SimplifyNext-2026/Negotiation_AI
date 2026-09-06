from unittest.mock import Mock

from scripts import verify_restart_persistence as harness


def test_policy_snapshot_closes_sqlite_handle(monkeypatch, tmp_path):
    connection = Mock()
    connection.execute.return_value.fetchone.return_value = None
    monkeypatch.setattr(harness.sqlite3, "connect", lambda _: connection)
    assert harness.read_policy_row(tmp_path / "test.sqlite3") is None
    connection.close.assert_called_once()
