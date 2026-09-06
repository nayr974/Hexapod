"""`body/deploy/_common.py`: `@secret:NAME` references in `overrides.env`.

Task 10 Part B.1. `body/env/overrides.env` is TRACKED and its own first line
promises it never holds a secret, but the robot now needs `REACHYD_TOKEN` --
the credential for the brain's `/robot` socket -- in the merged `.env`. The
resolution: the tracked file holds `REACHYD_TOKEN=@secret:REACHYD_TOKEN`, and
the deploy tool reads the value out of `~/.config/hexapod/robot-secrets.env`
(0600, outside the repository) immediately before the merge.

Four things are pinned here, and the last one is the point of the exercise:

  * `test_a_reference_resolves_*`   the reference becomes the value, and only
                                    an anchored `@secret:NAME` is a reference;
  * `test_a_missing_*`              a missing file, a missing name, an empty
                                    value and a loose mode are all hard exits,
                                    never a silent empty token -- deploying an
                                    empty credential is the exact failure
                                    Part B is closing;
  * `test_a_literal_secret_*`       the guard that makes overrides.env's "no
                                    secrets" promise enforced instead of
                                    documented;
  * `test_the_resolved_value_*`     the resolved token appears NOWHERE in what
                                    the deploy prints: not in the masked diff,
                                    not in the merge notes, not in `mask_text`
                                    of the merged file. Masking already covers
                                    it because `REACHYD_TOKEN` matches
                                    KEY|TOKEN|SECRET|PASSWORD -- this asserts
                                    it rather than trusting the regex.

Offline, no robot, no `$HOME`: `SECRETS_FILE` is passed in explicitly (and is
also overridable with `$HEXAPOD_SECRETS_FILE` for the real tools).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DEPLOY_DIR = REPO_ROOT / "body" / "deploy"
if str(DEPLOY_DIR) not in sys.path:
    # Same shim as test_daemon_api.py: body/deploy/ is stdlib-only scripts,
    # not a package, because a deploy must run before `uv sync` has.
    sys.path.insert(0, str(DEPLOY_DIR))

import _common  # noqa: E402
from _common import (  # noqa: E402
    OVERRIDES,
    SECRET_REF_RE,
    check_no_literal_secrets,
    diff_env,
    is_secret,
    load_overrides,
    mask_text,
    merge_overrides,
    parse_env,
    resolve_secret_refs,
)

#: Long enough to look like the real thing (43 chars, `secrets.token_urlsafe(32)`)
#: and distinctive enough that a substring search for it cannot false-negative.
FAKE_TOKEN = "TESTONLYTESTONLYzzzz-_0123456789abcdefghijk"


def secrets_file(tmp_path: Path, body: str, *, mode: int = 0o600) -> Path:
    path = tmp_path / "robot-secrets.env"
    path.write_text(body, encoding="utf-8")
    path.chmod(mode)
    return path


# ---------------------------------------------------------------------------
# Resolution
# ---------------------------------------------------------------------------

def test_a_reference_resolves_to_the_value_in_the_secrets_file(tmp_path):
    path = secrets_file(tmp_path, f"REACHYD_TOKEN={FAKE_TOKEN}\n")
    out = resolve_secret_refs(
        {"REACHYD_URL": "ws://10.0.0.42:18792/robot",
         "REACHYD_TOKEN": "@secret:REACHYD_TOKEN"},
        path=path,
    )
    assert out["REACHYD_TOKEN"] == FAKE_TOKEN
    assert out["REACHYD_URL"] == "ws://10.0.0.42:18792/robot"  # untouched


def test_a_reference_may_name_a_different_key(tmp_path):
    """The name after the colon is the secrets-file key, not the .env key."""
    path = secrets_file(tmp_path, f"BODY_SOCKET_TOKEN={FAKE_TOKEN}\n")
    out = resolve_secret_refs({"REACHYD_TOKEN": "@secret:BODY_SOCKET_TOKEN"},
                              path=path)
    assert out["REACHYD_TOKEN"] == FAKE_TOKEN


@pytest.mark.parametrize("value", [
    "@secretly-not-a-ref",          # `@secret` without the colon
    " @secret:REACHYD_TOKEN",       # not anchored at the start
    "@secret:REACHYD_TOKEN extra",  # not anchored at the end
    "prefix@secret:REACHYD_TOKEN",
    "@secret:",                     # no name
    "@secret:9lives",               # not an identifier
])
def test_a_value_that_only_looks_like_a_reference_is_data(tmp_path, value):
    """Anchored, whole-value, identifier-named. Everything else is a value."""
    assert SECRET_REF_RE.match(value) is None
    path = secrets_file(tmp_path, f"REACHYD_TOKEN={FAKE_TOKEN}\n")
    assert resolve_secret_refs({"SOME_URL": value}, path=path)["SOME_URL"] == value


def test_no_reference_means_the_secrets_file_is_never_opened(tmp_path):
    """A deploy that needs no secret must not require the file to exist."""
    missing = tmp_path / "does-not-exist.env"
    out = resolve_secret_refs({"AMBIENT_AUDIO_ENABLED": "false"}, path=missing)
    assert out == {"AMBIENT_AUDIO_ENABLED": "false"}


# ---------------------------------------------------------------------------
# Hard failures -- never a silent empty
# ---------------------------------------------------------------------------

def test_a_missing_secrets_file_is_a_hard_exit(tmp_path):
    with pytest.raises(SystemExit):
        resolve_secret_refs({"REACHYD_TOKEN": "@secret:REACHYD_TOKEN"},
                            path=tmp_path / "nope.env")


def test_a_missing_name_is_a_hard_exit(tmp_path, capsys):
    path = secrets_file(tmp_path, "SOMETHING_ELSE=x\n")
    with pytest.raises(SystemExit):
        resolve_secret_refs({"REACHYD_TOKEN": "@secret:REACHYD_TOKEN"}, path=path)
    err = capsys.readouterr().err
    assert "REACHYD_TOKEN" in err
    assert "SOMETHING_ELSE" in err  # the error says what the file does define


def test_an_empty_secret_is_a_hard_exit(tmp_path):
    """An empty token on the robot is no credential at all: refuse it."""
    path = secrets_file(tmp_path, "REACHYD_TOKEN=\n")
    with pytest.raises(SystemExit):
        resolve_secret_refs({"REACHYD_TOKEN": "@secret:REACHYD_TOKEN"}, path=path)


def test_a_group_or_world_readable_secrets_file_is_a_hard_exit(tmp_path):
    path = secrets_file(tmp_path, f"REACHYD_TOKEN={FAKE_TOKEN}\n", mode=0o640)
    with pytest.raises(SystemExit):
        resolve_secret_refs({"REACHYD_TOKEN": "@secret:REACHYD_TOKEN"}, path=path)
    path.chmod(0o600)
    assert resolve_secret_refs({"REACHYD_TOKEN": "@secret:REACHYD_TOKEN"},
                               path=path)["REACHYD_TOKEN"] == FAKE_TOKEN


# ---------------------------------------------------------------------------
# The guard on overrides.env itself
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("key", ["REACHYD_TOKEN", "CORTEX_AUTH_TOKEN",
                                 "SOME_API_KEY", "DB_PASSWORD", "X_SECRET"])
def test_a_literal_secret_in_the_overrides_is_refused(key):
    """overrides.env is tracked; a literal there is a secret in git."""
    assert is_secret(key)
    with pytest.raises(SystemExit):
        check_no_literal_secrets({key: "an-actual-value"})


def test_the_guard_allows_empty_and_reference_values():
    check_no_literal_secrets({
        "REACHYD_TOKEN": "@secret:REACHYD_TOKEN",
        "CORTEX_AUTH_TOKEN": "",
        "REACHYD_URL": "ws://10.0.0.42:18792/robot",
    })


def test_the_repos_own_overrides_file_passes_the_guard():
    """The file this repo ships must satisfy its own promise."""
    overrides = parse_env(OVERRIDES.read_text(encoding="utf-8"))
    check_no_literal_secrets(overrides)
    assert overrides["REACHYD_TOKEN"] == "@secret:REACHYD_TOKEN"


def test_load_overrides_guards_before_it_resolves(tmp_path):
    path = secrets_file(tmp_path, f"REACHYD_TOKEN={FAKE_TOKEN}\n")
    with pytest.raises(SystemExit):
        load_overrides("REACHYD_TOKEN=literal-value\n", path=path)
    out = load_overrides("REACHYD_TOKEN=@secret:REACHYD_TOKEN\n", path=path)
    assert out == {"REACHYD_TOKEN": FAKE_TOKEN}


def test_the_secrets_file_path_honours_the_environment(monkeypatch, tmp_path):
    """`$HEXAPOD_SECRETS_FILE`, so nothing here has to write to $HOME."""
    monkeypatch.setenv("HEXAPOD_SECRETS_FILE", str(tmp_path / "elsewhere.env"))
    import importlib

    reloaded = importlib.reload(_common)
    try:
        assert reloaded.SECRETS_FILE == tmp_path / "elsewhere.env"
    finally:
        monkeypatch.delenv("HEXAPOD_SECRETS_FILE")
        importlib.reload(_common)


# ---------------------------------------------------------------------------
# The resolved value never reaches any output
# ---------------------------------------------------------------------------

def test_the_resolved_value_is_masked_in_the_deploy_diff(tmp_path):
    """The whole point: what a deploy prints must not contain the token.

    This is the same path `robot_deploy.py` walks -- parse the pulled file,
    resolve, merge, diff -- with the diff rendered exactly as the tool renders
    it. `mask()` covers it because `REACHYD_TOKEN` matches the secret rule;
    asserting it here means a future rename of the key cannot quietly unmask.
    """
    path = secrets_file(tmp_path, f"REACHYD_TOKEN={FAKE_TOKEN}\n")
    base_text = (
        "# the robot's live .env\n"
        "REACHYD_URL=ws://10.0.0.26:18792/robot\n"
        "REACHYD_TOKEN=\n"
        "CORTEX_AUTH_TOKEN=an-existing-voice-token\n"
    )
    overrides = load_overrides(
        "REACHYD_URL=ws://10.0.0.42:18792/robot\n"
        "REACHYD_TOKEN=@secret:REACHYD_TOKEN\n",
        path=path,
    )
    merged_text, notes = merge_overrides(base_text, overrides)

    # The merged file itself DOES carry the value -- it is written 0600 and
    # scp'd to the robot. That is the one place it is allowed to be.
    assert FAKE_TOKEN in merged_text

    printed = "\n".join(
        notes
        + diff_env(parse_env(base_text), parse_env(merged_text),
                   old_label="robot", new_label="merged")
    )
    assert FAKE_TOKEN not in printed
    assert "REACHYD_TOKEN" in printed
    assert f"<masked:{len(FAKE_TOKEN)} chars>" in printed
    # And the URL, which is not a secret, is still legible.
    assert "10.0.0.42" in printed


def test_the_resolved_value_is_masked_by_mask_text_too(tmp_path):
    """`mask_text` is the other exit: log tails, error bodies, free text."""
    path = secrets_file(tmp_path, f"REACHYD_TOKEN={FAKE_TOKEN}\n")
    value = resolve_secret_refs({"REACHYD_TOKEN": "@secret:REACHYD_TOKEN"},
                                path=path)["REACHYD_TOKEN"]
    for blob in (f"REACHYD_TOKEN={value}",
                 f"connecting with Authorization: Bearer {value}",
                 f"ws://10.0.0.42:18792/robot?token={value}"):
        assert value not in mask_text(blob)
