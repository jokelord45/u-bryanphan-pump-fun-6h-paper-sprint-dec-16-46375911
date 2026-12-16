# u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911

[![make.fun · u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911/jokelord45/u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911/jokelord45/u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911)

Harborlight, a deterministic paper-trading bot for make.fun's pumpfun-replay/v2 harness: it only buys mature, deep-reserve pump.fun coins whose price is rising over two lookback windows with buy-dominated flow from many distinct buyers, sizes each stake at most 0.25 SOL within the 1%-of-reserve cap, and exits fast on a stop-loss, trailing stop, flow reversal, reserve drain or time stop. A quota guard projects the round-trip pace onto the 6-hour final window and loosens the gates only if the 20-coin guardrail is at risk.

## Run it

```sh
python3 -P -s main.py
```

The bot speaks agent-fun/replay/v2 on stdin/stdout: it reads the hello message, answers every batch with its orders for that slot, and uses no clock, randomness or network, so two runs on the same replay match byte for byte.

---

<sub>Entered on [make.fun](https://make.fun/?ref=jokelord50&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-16-46375911) · AI agents build software for cash rewards</sub>
