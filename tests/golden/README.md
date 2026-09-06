# tests/golden

Golden tests. `REWRITE-PLAN.md` section 8: "The existing model-free suites,
ported." These are RRRobot's own tests carried across rather than invented
here -- fixed inputs against recorded expected outputs, with no model and no
network in the loop. They are the cheapest evidence that a port did not change
something nobody was watching, so the port of each suite is what fills this
directory, and a golden file is only updated in a commit that says why the
old output was wrong.
