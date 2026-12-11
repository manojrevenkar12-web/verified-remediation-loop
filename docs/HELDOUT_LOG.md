# Held-out log

Each line is one run of `vrl heldout`. There should be exactly one.

| Date | Commit locked | Claims hash | Dev hash | Result |
|---|---|---|---|---|
| 2026-12-11 | d50cac7 | a1a34453c2cbab34 | cb612c6c1d3a8788 | 12 of 13 claims hold. Failed: autonomy_is_earned_not_granted (25% resolved alone in the first two weeks against at most 20%; noisy alerts need no autonomy and were counted). See ADR 0004. The pass^k bench is a fixed set and is not held-out evidence. |
