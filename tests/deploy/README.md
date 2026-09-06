# `tests/deploy/` — the robot deploy tools, offline

Task 10 Part A.4. `body/deploy/` is four stdlib-only scripts that drive `ssh`,
`scp` and RRRobot's own `deploy_to_robot_mac.sh`; they are not a package and
they must run before `uv sync` has happened, so these tests put
`body/deploy/` on `sys.path` themselves rather than importing a module.

Nothing here touches the robot. `daemon_api` takes its HTTP through a
`Transport` and its `sleep`/`monotonic` as arguments precisely so the waits
can be tested: a stub answers from a script and a fake clock advances only
when the code sleeps, so a 60-second deadline is a microsecond assertion.
`make test` runs them with no robot on the LAN.

`test_secret_refs.py` is task 10 Part B.1: `@secret:NAME` in
`body/env/overrides.env`, resolved from `~/.config/hexapod/robot-secrets.env`
at deploy time. It never reads `$HOME` — the secrets path is a parameter, and
`$HEXAPOD_SECRETS_FILE` overrides the module default. The case worth knowing
about is `test_the_resolved_value_is_masked_in_the_deploy_diff`: it runs the
real parse → resolve → merge → diff path with a known token and greps the
printed output for it, so masking of a deployed credential is asserted rather
than inferred from the key-name regex.
