# 0004: The first weeks were not as quiet as claimed

## What happened

The held-out run failed one of 13 claims, `autonomy_is_earned_not_granted`. It said the agent would resolve at most
20% of incidents alone in the first two weeks; it resolved 25% (27% and 23%). The other two parts of the claim held:
56% resolved alone in the last four weeks, and median recovery fell from 21.5 to 12 minutes between the halves.

## Why

"Resolved alone" counts every incident closed without a person, including ones that change nothing in production:
noisy alerts the agent annotates and leaves (95% of them are handled alone from day one) and nothing else. Those
actions are free of autonomy by design (`none` and `escalate` never need approval), so they were never part of what
has to be earned. The held-out weeks happened to start with more noisy alerts than the dev weeks; the claim mixed a
quantity that is earned with one that is not.

## What we did

Nothing to the result. The claim stays failed in the README. The right measure is the share of *changes* made
without approval, which starts at zero by construction; a future study should pre-register that instead.

## Also worth saying

The pass^k bench is a fixed set of 60 incidents (seed `bench`), the same in the dev and held-out runs, as a benchmark
should be. Its numbers did not change between the two runs and are not held-out evidence.
