"""Tests for the volume retrieval measurement script (#258)."""

from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import generate_volume_data as gvd
import measure_volume_retrieval as mvr
import psycopg
import pytest
from alembic import command
from fakes import FakeEmbeddingModel

from easyoptics.bootstrap import EMBEDDING_MODEL_VAR, QUERY_DB_ENV_VAR

PASSWORD = uuid4().hex
QUERY_SECRET = uuid4().hex
PIECES = (uuid4().hex[:12], uuid4().hex[:12], uuid4().hex[:12])
VOLUME_URL = f"postgresql+psycopg://owner:{PASSWORD}@db-a:5432/easyoptics_volume"
DEV_URL = f"postgresql+psycopg://owner:{PASSWORD}@db-a:5432/easyoptics"
TEST_URL = f"postgresql+psycopg://owner:{PASSWORD}@db-a:5432/easyoptics_test"


def _env(**overrides: str | None) -> dict[str, str]:
    env = {
        gvd.VOLUME_URL_VAR: VOLUME_URL,
        gvd.DATABASE_URL_VAR: DEV_URL,
        gvd.TEST_DATABASE_URL_VAR: TEST_URL,
        QUERY_DB_ENV_VAR: QUERY_SECRET,
        EMBEDDING_MODEL_VAR: "fake:model",
    }
    for key, value in overrides.items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    return env


@pytest.fixture
def no_connection(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    calls: list[str] = []

    def connect(*args: object, **kwargs: object) -> None:
        calls.append("connect")
        raise AssertionError("a connection was opened")

    def upgrade(*args: object, **kwargs: object) -> None:
        calls.append("upgrade")
        raise AssertionError("a migration was run")

    monkeypatch.setattr(psycopg, "connect", connect)
    monkeypatch.setattr(command, "upgrade", upgrade)
    yield calls


UNSAFE_TARGETS = {
    "development url missing": _env(**{gvd.DATABASE_URL_VAR: None}),
    "real name with suffix": _env(
        **{
            gvd.DATABASE_URL_VAR: f"postgresql+psycopg://a:{PASSWORD}@h1/real_volume",
            gvd.VOLUME_URL_VAR: f"postgresql+psycopg://b:{PASSWORD}@h2/real_volume",
        }
    ),
    "test name with suffix": _env(
        **{
            gvd.TEST_DATABASE_URL_VAR: f"postgresql+psycopg://a:{PASSWORD}@h1/t_volume",
            gvd.VOLUME_URL_VAR: f"postgresql+psycopg://b:{PASSWORD}@h2/t_volume",
        }
    ),
}


@pytest.mark.parametrize("env", UNSAFE_TARGETS.values(), ids=UNSAFE_TARGETS.keys())
def test_rejects_other_databases_without_connecting(
    env: dict[str, str],
    no_connection: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = mvr.main(["--documents", "2", "--chunks", "4"], env)

    captured = capsys.readouterr()
    assert code == 1
    assert no_connection == []
    assert captured.err.startswith("error:")
    assert PASSWORD not in captured.out + captured.err
    assert QUERY_SECRET not in captured.out + captured.err


def test_verdict_fails_on_latency_or_missing_results() -> None:
    top_k = 5
    ok_summary = {"total_ms": {"p95": 1_000.0}, "min_result_count": top_k}
    slow_summary = {"total_ms": {"p95": 1_001.0}, "min_result_count": top_k}
    thin_summary = {"total_ms": {"p95": 10.0}, "min_result_count": top_k - 1}

    assert mvr.pass_meets_targets(ok_summary, top_k=top_k)
    assert not mvr.pass_meets_targets(slow_summary, top_k=top_k)
    assert not mvr.pass_meets_targets(thin_summary, top_k=top_k)

    failing_report, exit_code = _report_with_passes(
        ((slow_summary,),),
        states=(mvr.STATE_ALL_CURRENT,),
    )
    assert exit_code == 1
    assert failing_report["passed"] is False

    passing_report, exit_code = _report_with_passes(
        ((ok_summary, ok_summary),),
        states=(mvr.STATE_ALL_CURRENT,),
    )
    assert exit_code == 0
    assert passing_report["passed"] is True


def _report_with_passes(
    pass_groups: tuple[tuple[dict[str, Any], ...], ...],
    *,
    states: tuple[str, ...],
) -> tuple[dict[str, Any], int]:
    """Build a minimal report like ``run`` would when only pass targets differ."""
    states_report: dict[str, object] = {}
    overall = True
    for state_name, summaries in zip(states, pass_groups, strict=True):
        passes = [
            {"pass": index + 1, **summary} for index, summary in enumerate(summaries)
        ]
        state_ok = all(
            mvr.pass_meets_targets(summary, top_k=5) for summary in summaries
        )
        states_report[state_name] = {"passes": passes}
        overall = overall and state_ok
    return {"states": states_report, "passed": overall}, 0 if overall else 1


def test_errors_hide_credentials(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(mvr, "build_embedding_model_from_env", lambda env: None)

    code = mvr.main(["--documents", "2", "--chunks", "4"], _env())

    captured = capsys.readouterr()
    assert code == 1
    assert "EASYOPTICS_EMBEDDING_MODEL" in captured.err
    assert QUERY_SECRET not in captured.out + captured.err
    assert PASSWORD not in captured.out + captured.err

    env = _env(**{QUERY_DB_ENV_VAR: None})
    monkeypatch.setattr(
        mvr,
        "build_embedding_model_from_env",
        lambda e: FakeEmbeddingModel(dimensions=gvd.EMBEDDING_DIMENSIONS),
    )

    code = mvr.main(["--documents", "2", "--chunks", "4"], env)

    captured = capsys.readouterr()
    assert code == 1
    assert QUERY_DB_ENV_VAR in captured.err
    assert QUERY_SECRET not in captured.out + captured.err

    def connect(*args: object, **kwargs: object) -> None:
        raise RuntimeError(f"failed with {VOLUME_URL} and {QUERY_SECRET}")

    monkeypatch.setattr(psycopg, "connect", connect)

    code = mvr.main(["--documents", "2", "--chunks", "4"], _env())

    captured = capsys.readouterr()
    shown = captured.out + captured.err
    assert code == 1
    assert "error: RuntimeError" in captured.err
    assert VOLUME_URL not in shown
    assert QUERY_SECRET not in shown
    assert PASSWORD not in shown


def test_redact_hides_query_role_password() -> None:
    message = f"connect failed: {QUERY_SECRET} via {VOLUME_URL}"
    redacted = gvd.redact(message, _env())
    assert QUERY_SECRET not in redacted
    assert VOLUME_URL not in redacted
    assert redacted == "connect failed: *** via ***"
