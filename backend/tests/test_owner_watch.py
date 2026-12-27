from unittest.mock import Mock

from backend import owner_watch


def test_alert_once_then_recover_and_retry_failed_alert(tmp_path, monkeypatch):
    alert = Mock(side_effect=[False, True, True])
    monkeypatch.setattr(
        owner_watch,
        "probe",
        Mock(side_effect=[False, True, False, False, False, False, False, True, True]),
    )
    monkeypatch.setattr(owner_watch, "alert", alert)
    args = tmp_path / "state.json", tmp_path / "empty", 42
    assert [owner_watch.run(*args) for _ in range(9)] == [0, 0, 0, 0, 1, 0, 0, 0, 0]
    assert [call.args[-1] for call in alert.call_args_list] == [True, True, False]
