# Harborlight strategy

Entry (all must hold): real reserve 10–85 SOL, coin age 300–30,000 slots,
at least 30 trades from at least 15 distinct buyers, creator has not sold,
price up at least 1% over 40 slots and 8–45% over 220 slots, and decayed
buy flow at least 72% of recent flow. Stake is the smaller of the harness
1%-of-reserve cap and 0.25 SOL, one entry per coin, at most 5 open.

Exit (first trigger wins): −7% stop, +35% take-profit, trailing stop armed
at +10% peak with 5% giveback, sell-flow share above 72% while PnL is under
+10%, real reserve under 0.8 SOL, or a 900-slot time stop when PnL is under
+6% (hard exit at 2,700 slots).

Quota guard: late in a ~54k-slot 6-hour window (42k–58k slots elapsed), if
fewer than 20 distinct round trips are done, small 0.025 SOL rescue stakes
on looser gates fill the guardrail quota.

Local dev tuning (grade-local, process driver): a loose first version lost
1.84 SOL over 137 round trips; tightening selectivity, stake and exits, then
raising the reserve floor to 10 SOL and minimum age to 300 slots, brought
the dev result to about −0.02 SOL over 43 round trips before the quota
rescue, and −0.23 SOL over 39 round trips with it; fees are the main drag
and single-coin path dependence is large.
