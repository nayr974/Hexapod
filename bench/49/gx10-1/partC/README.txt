Task 49 Part C -- raw reads. READ ONLY; no engine calls, no edits.

api-server-access-1621-1622.txt
  query: docker logs -t --since 2026-09-19T16:21:40Z --until 2026-09-19T16:22:30Z \
         qwen38-flash 2>&1 | grep -a "INFO:  " | sed 's/(APIServer pid=1) //'
  n=34 uvicorn access lines. These were filtered OUT of Part A's
  reads/engine-window-1610-1630.log (which kept only Engine 000 + PLE lines).
  uvicorn writes this line at http.response.start
  (uvicorn/protocols/http/httptools_impl.py:470-485), and starlette sends
  http.response.start BEFORE iterating the body (starlette/responses.py:249-250).
  So for a STREAMING request the stamp is post-render, pre-first-token; for a
  NON-STREAMING request it is the completion.

warm-cache-counters-1615-1630.txt
  query: sqlite3 'file:~/.local/share/hexapod/hexapod.db?mode=ro' over table
  `ledger`, source='model_gateway'. NOTE the json column is DOUBLE-ENCODED:
  json_extract(json,'$') first, then json_extract on the result.
