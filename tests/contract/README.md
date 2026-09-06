# tests/contract

Contract tests. `REWRITE-PLAN.md` section 8: "Both sides of each protocol in
section 5 against the schema, including the old Pi app against the new
brain." The protocols are frozen in `docs/contracts/` -- body protocol v1,
voice protocol v1, base protocol v1, model gateway, store, console API -- and
`docs/contracts/README.md` names this directory as where their conformance
tests live.

Both sides matters: a producer that emits a valid frame and a consumer that
accepts every valid frame are two different claims, and a schema alone tests
neither. "The old Pi app against the new brain" is the compatibility that
keeps Phase 2 runnable before the thin body app of Phase 5 exists.

Changing a contract is a commit that touches the document, its schema, and the
test here, together.
