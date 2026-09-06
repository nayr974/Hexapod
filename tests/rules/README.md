# tests/rules

Rules tests. `REWRITE-PLAN.md` section 8: "Every extracted pure function gets
table-driven tests from the recorded reason: floor score, route pressure,
identity gates, persistence decay, hallucination filter, silence classifier,
admission, the six turn-end paths." The behaviour under test is the behaviour
extracted into `docs/rules/` with its source lines and its reason, so each
table row can cite the rule it came from; a test here that no rule document
justifies is a test of an accident. These run model-free and in milliseconds,
and they are the suite that says a re-derived pure function still decides what
the old one decided.
