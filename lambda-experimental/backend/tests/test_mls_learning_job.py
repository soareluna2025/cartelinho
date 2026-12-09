import json

from backend.leagues.mls import learning_job


def test_daily_learning_runs_shadow_after_learning_and_reports_both(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(learning_job, "run_learning_job", lambda: {
        "engine_id": "mls", "generated_at": "2026-12-09T00:00:00Z",
        "matches_loaded": 100, "formula_version": "active-v1",
        "metrics": {}, "fixtures_access": "read_only",
        "scheduled_snapshots": 4, "promotion_status": "not_authorized",
    })
    monkeypatch.setattr(learning_job, "run_shadow_cycle", lambda: (
        calls.append("shadow") or {"status": "completed", "snapshots_proposed": 8}
    ))
    assert learning_job.main() == 0
    payload = json.loads(capsys.readouterr().out)
    assert calls == ["shadow"]
    assert payload["scheduled_snapshots"] == 4
    assert payload["shadow"]["snapshots_proposed"] == 8


def test_shadow_error_is_reported_without_breaking_daily_backup_success_hook(monkeypatch, capsys):
    monkeypatch.setattr(learning_job, "run_learning_job", lambda: {
        "engine_id": "mls", "generated_at": "2026-12-09T00:00:00Z",
        "matches_loaded": 100, "formula_version": "active-v1",
        "metrics": {}, "fixtures_access": "read_only",
        "scheduled_snapshots": 4, "promotion_status": "not_authorized",
    })
    def fail_shadow():
        raise RuntimeError("shadow test error")
    monkeypatch.setattr(learning_job, "run_shadow_cycle", fail_shadow)
    assert learning_job.main() == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["shadow"]["status"] == "error"
    assert payload["shadow"]["active_formula_changed"] is False
