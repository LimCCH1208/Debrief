from __future__ import annotations


def test_packaged_curriculum_cache_smoke_restores_learning_evidence(capsys) -> None:
    from debrief.engine.curriculum_cache_smoke import (
        run_packaged_curriculum_cache_smoke,
    )

    assert run_packaged_curriculum_cache_smoke() == 0
    assert (
        "curriculum cache recovery and project identity smoke passed"
        in capsys.readouterr().out
    )
