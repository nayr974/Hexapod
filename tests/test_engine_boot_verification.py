"""Task 57 D: exact boot identity, not the metrics block-size heuristic."""
import json
import subprocess

import pytest


def test_boot_parse_requires_serve_block_and_snapshot():
    from brain.engine_boot import parse_boot
    text = ("Initializing a V1 LLM engine "
            "model='/hf/hub/models--local-inference-lab--M/snapshots/abc'\n"
            "Setting attention block size to 1600 tokens\nApplication startup complete.")
    got = parse_boot(text)
    assert got['block'] == 1600 and got['repo'] == 'local-inference-lab/M'
    assert got['snapshot'] == 'abc'
    with pytest.raises(ValueError):
        parse_boot(text.replace('Application startup complete.', 'still loading'))


def test_docker_failure_is_unavailable_not_agreement():
    from brain.engine_boot import read_boot
    def unavailable(*a, **kw):
        raise subprocess.TimeoutExpired('docker', 1)
    got = read_boot('engine', run=unavailable)
    assert got['status'] == 'unavailable'
    assert got['block'] is None


def test_changed_container_during_read_is_not_verified():
    from brain.engine_boot import read_boot
    count = [0]
    def run(argv, **kw):
        if argv[1] == 'inspect':
            count[0] += 1
            return subprocess.CompletedProcess(argv, 0, json.dumps({
                'Id': str(count[0]), 'Image': 'image',
                'State': {'Running': True, 'StartedAt': '2026-09-22T00:00:00Z'}}), '')
        return subprocess.CompletedProcess(argv, 0,
            "model='/hf/hub/models--a--b/snapshots/abc'\n"
            "Setting attention block size to 1600 tokens\nApplication startup complete.", '')
    assert read_boot('engine', run=run)['status'] == 'unavailable'


def test_warning_distinguishes_mismatch_agreement_and_unavailable():
    from brain.engine_boot import compare_boot
    boot = dict(status='verified', block=1600, repo='local/model', snapshot='abc')
    lock = dict(error=None, repo='local/model', snapshot='abc')
    assert compare_boot(boot, 1600, lock)['warnings'] == []
    got = compare_boot(boot, 800, lock)
    assert got['block_agrees'] is False and got['lock_agrees'] is True
    assert '800' in got['warnings'][0] and '1600' in got['warnings'][0]
    assert compare_boot(boot, 1600, {**lock, 'snapshot': 'old'})['lock_agrees'] is False
    unavailable = compare_boot({'status': 'unavailable'}, 1600, lock)
    assert unavailable['block_agrees'] is None and unavailable['lock_agrees'] is None


def test_old_boot_read_does_not_tail_before_time_filter():
    from brain.engine_boot import read_boot
    def run(argv, **kw):
        assert kw['timeout'] == 2.0
        if argv[1] == 'inspect':
            return subprocess.CompletedProcess(argv, 0, json.dumps({
                'Id': 'same', 'Image': 'image',
                'State': {'Running': True, 'StartedAt': '2026-09-21T00:00:00Z'}}), '')
        assert '--tail' not in argv  # Docker tail then until can discard the entire boot
        return subprocess.CompletedProcess(argv, 0,
            "model='/hf/hub/models--a--b/snapshots/abc'\n"
            "Setting attention block size to 1600 tokens\nApplication startup complete.", '')
    result = read_boot('engine', run=run)
    assert result['status'] == 'verified' and result['block'] == 1600
