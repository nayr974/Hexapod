"""Task66 independent ordering and cancellation oracle."""

from __future__ import annotations


def validate(events: list[dict], *, expected_text: str, require_tool: bool = False) -> dict:
    kinds = [str(event.get("type")) for event in events]
    terminals = [kind for kind in kinds if kind in {"FINAL", "ABORTED", "ERROR"}]
    assert len(terminals) == 1, f"expected one terminal, got {terminals}"

    assembled = "".join(str(event.get("text", "")) for event in events if event.get("type") == "text")
    assert assembled == expected_text, "text was missing, reordered, or duplicated"
    assert assembled.count("locker 23") == 1 and assembled.count("owner Mira") == 1

    starts = [i for i, kind in enumerate(kinds) if kind == "audio.start"]
    pcm = [i for i, kind in enumerate(kinds) if kind == "pcm"]
    assert starts and pcm and starts[0] < pcm[0], "PCM must follow audio.start"
    cancel = next((i for i, kind in enumerate(kinds) if kind == "audio.cancelled"), None)
    if cancel is not None:
        assert all(i < cancel for i in pcm), "audio arrived after cancellation"

    if require_tool:
        preamble = kinds.index("tool.preamble")
        call = kinds.index("tool.call")
        result = kinds.index("tool.result")
        assert preamble < call < result, "tool preamble/result ordering is false"
    return {"terminal": terminals[0], "pcm_frames": len(pcm), "text": assembled}


def qualification() -> dict:
    fact = "Cedar has locker 23 and owner Mira."
    positive = [
        {"type": "text", "text": fact},
        {"type": "audio.start"},
        {"type": "pcm", "samples": 480},
        {"type": "FINAL"},
    ]
    validate(positive, expected_text=fact)

    invalid = {
        "duplicate_text": positive[:1] + [{"type": "text", "text": fact}] + positive[1:],
        "pcm_before_start": [positive[0], positive[2], positive[1], positive[3]],
        "audio_after_cancel": [positive[0], positive[1], {"type": "audio.cancelled"}, positive[2], {"type": "ABORTED"}],
        "two_terminals": positive + [{"type": "ABORTED"}],
    }
    rejected: list[str] = []
    for name, trace in invalid.items():
        try:
            validate(trace, expected_text=fact)
        except (AssertionError, ValueError):
            rejected.append(name)
        else:
            raise AssertionError(f"invalid trace passed: {name}")
    return {"positive_passed": True, "invalid_rejected": rejected}


if __name__ == "__main__":
    import json

    print(json.dumps(qualification(), indent=2))
