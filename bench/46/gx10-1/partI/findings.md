# Task 46 Part I -- the fold trigger and its budget (gx10-1, read-only, 2026-09-18)

TRIGGER   history.py:1029-1030 `at_ceiling = sealed_blocks >= max_blocks`
          -> history.py:1080-1094 `may_summarise` -> history.py:1127-1140 `fold_ready`
          -> app.py:2863-2891 (the caller), app.py:3006-3010 (install + reseal + warm)
BUDGET    DEFAULT_MAX_BLOCKS = 8  (history.py:465), env BRAIN_HISTORY_MAX_BLOCKS=8
GATES     DEFAULT_FOLD_SILENCE_S = 20.0 (history.py:481), DEFAULT_FOLD_BACKSTOP_BLOCKS = 4 (history.py:497)
          Neither is set in the live brain.env -> defaults. Backstop = 12 sealed blocks; NEVER fired
          (all 194 folds since 2026-09-06 carry blocks_before = 8).
BLOCK     BRAIN_PREFIX_BLOCK=800 (live brain.env:120, present since 2026-09-11)
ENGINE    :18300/v1/models -> id qwen3.8-flash-next, max_model_len = 131072
BIAS      count()'s -2,096 does NOT move the trigger: seal() uses
          region_tokens = aligned.tokens_after - base_tokens (history.py:1573), a DIFFERENCE of two
          counts from the same counter, so a constant offset cancels.
RATE      1 fold / 7.9 terminal turns (median 7, n=95, reachy, 2026-09-12..18)
          median gap between folds 10.9 min; 65/95 gaps < 60 min; 96 folds over 7 days
CACHED    tier-A `turn` calls, 2026-09-18 15:16-22:42Z, uncached <= 400, cached 13,600..20,800, n=38:
          ttft = 403 - 0.0034*cached ms ; 95% CI on slope [-0.029, +0.022] ms/token
          -> +1,000 cached tokens = -3.4 ms, CI [-29, +22] ms. Indistinguishable from zero.
          `warm` calls, uncached 1,500-1,700, n=49: -0.037 ms/tok, CI [-0.089, +0.014].
FOLD COST observed, 4 folds today (21:46/21:54/22:01/22:29Z):
          +1.3 s a `warm` at uncached 1,569/1,613/2,370/1,615 (983-1,512 ms)
          next `turn` at uncached 880/149/766/1,886 (822/346/631/2,118 ms)
