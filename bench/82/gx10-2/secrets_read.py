"""Read one value from a gitignored env file, in-process.

The rule this obeys: an env file holding a secret is NEVER sourced, its values
are read by a parser that does not execute, and none is ever printed or placed
in a process argv. Earlier in this series an attempt to pass the live TTS key
on a container command line was refused by the permission classifier as
credential leakage, and that refusal was correct.
"""
import pathlib

ENV = pathlib.Path.home() / ".config/hexapod/speech-box.env"


def env_value(name, path=ENV):
    """The value of `name`, or "" if absent. Never logged by this module."""
    try:
        for line in pathlib.Path(path).read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            if k.strip() == name:
                v = v.strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                    v = v[1:-1]
                return v
    except OSError:
        pass
    return ""


def yaml_api_key(path=pathlib.Path.home() / ".config/hexapod/stt-api-key.yaml"):
    """The STT server's `api-key:` from its YAML config, without a YAML parser
    and without executing anything. Never logged."""
    try:
        for line in pathlib.Path(path).read_text().splitlines():
            s = line.strip()
            if s.startswith("api-key:"):
                v = s.split(":", 1)[1].strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                    v = v[1:-1]
                return v
    except OSError:
        pass
    return ""
