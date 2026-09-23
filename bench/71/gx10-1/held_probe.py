"""Run task 67's fourth cancel phase alone. Placed beside package.py so ROOT resolves."""
import asyncio, json, os, sys
from pathlib import Path
import httpx
sys.path.insert(0, str(Path(__file__).resolve().parent))
from package import DispatchLedger, LedgerTts, MockTtsBackend, cancel_control, Qwen3TtsEngine

async def main():
    scratch = Path(sys.argv[1]); scratch.mkdir(parents=True, exist_ok=True)
    ledger = DispatchLedger(scratch / 'tickets.jsonl')
    mock = MockTtsBackend()
    inner = Qwen3TtsEngine(url='http://task66.invalid', api_key='', timeout=60.0)
    inner._client = httpx.AsyncClient(transport=httpx.MockTransport(mock.handle), timeout=60.0)
    tts = LedgerTts(inner, ledger)
    try:
        row = await cancel_control('cancel-held', 'held', ledger=ledger, tts=tts, scratch=scratch)
    finally:
        await tts.aclose()
    print(json.dumps({k: row.get(k) for k in (
        'phase','site','verdict','cancelled_frame_seen','bytes_at_cancel',
        'held_bytes_at_cancel','held_bytes_after_cancel','post_cancel_input_bytes')}))

asyncio.run(main())
