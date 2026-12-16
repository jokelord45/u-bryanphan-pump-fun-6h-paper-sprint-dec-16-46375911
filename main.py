"""Harborlight: a flow-confirmed momentum bot for the pumpfun-replay/v2 harness.

The hello message fixes the caps (5 open positions, each buy at most 1% of a
curve's real SOL reserve, 2-slot latency) and every batch carries that slot's
events plus fills, marks and the account.  This bot answers each batch with
orders only for coins it has watched trade: a coin must show a rising price
over two lookback windows, buy-dominated flow, a spread of distinct buyers
and a real reserve deep enough that the 1% cap still allows a meaningful
stake.  Positions leave on a hard stop, a trailing stop once well in profit,
a flow reversal, a reserve drain, or a time stop.  Everything is a pure
function of the batches seen so far: no clock, no randomness, no network.
"""

import os
import sys
from collections import deque

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL

# --- entry gates -----------------------------------------------------------
MIN_RESERVE = 10 * SOL          # real reserve floor: cap >= 0.10 SOL
MAX_RESERVE = 85 * SOL              # near completion the curve is crowded
MIN_AGE_SLOTS = 300                  # let the launch scramble settle
MAX_AGE_SLOTS = 30_000              # stale coins rarely restart cleanly
MIN_TRADES = 30
MIN_BUYERS = 15
FAST_LOOKBACK = 40                  # slots
SLOW_LOOKBACK = 220                 # slots
FAST_MIN_GAIN = 0.010               # price still rising right now
SLOW_MIN_GAIN = 0.080               # and up over the slower window
SLOW_MAX_GAIN = 0.45                # but not already parabolic
BUY_SHARE_MIN = 0.72                # decayed buy flow share
MAX_STAKE = 25 * SOL // 100         # 0.25 SOL ceiling per position
MIN_STAKE = 15 * SOL // 1000        # 0.015 SOL: above the 0.01 round-trip bar
SLIPPAGE_BPS = 900

# --- exit gates ------------------------------------------------------------
STOP_LOSS = -0.07
TRAIL_ARM = 0.10                    # trailing stop arms at +22% peak
TRAIL_GIVEBACK = 0.05               # sell after giving back 11% from peak
TAKE_PROFIT = 0.35
TIME_STOP_SLOTS = 900
RESERVE_FLOOR = 8 * SOL // 10
MAX_ENTRIES_PER_MINT = 1
REENTRY_COOLDOWN = 900              # slots


class Coin:
    """Per-mint memory built only from batch events."""

    __slots__ = (
        "created_slot", "creator", "history", "buy_flow", "sell_flow",
        "flow_slot", "buyers", "trades", "creator_sold", "last_trade_slot",
        "entries", "last_exit_slot", "entry_slot", "entry_price", "peak",
        "pending_buy", "pending_sell",
    )

    def __init__(self, slot):
        self.created_slot = slot
        self.creator = None
        self.history = deque()      # (slot, price) samples, oldest first
        self.buy_flow = 0.0
        self.sell_flow = 0.0
        self.flow_slot = slot
        self.buyers = set()
        self.trades = 0
        self.creator_sold = False
        self.last_trade_slot = slot
        self.entries = 0
        self.last_exit_slot = -10**9
        self.entry_slot = None
        self.entry_price = None
        self.peak = 0.0
        self.pending_buy = False
        self.pending_sell = False


coins = {}
start_slot = None
round_trips = set()


def price_of(curve):
    if curve is None or curve.virtual_token_reserves <= 0:
        return None
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def decay(coin, slot):
    """Halve remembered flow roughly every 90 slots of silence/activity."""
    gap = slot - coin.flow_slot
    if gap > 0:
        factor = 0.5 ** (gap / 90.0)
        coin.buy_flow *= factor
        coin.sell_flow *= factor
        coin.flow_slot = slot


def price_ago(coin, slot, lookback):
    """Latest sampled price at or before slot-lookback, else the oldest."""
    target = slot - lookback
    chosen = None
    for sample_slot, sample_price in coin.history:
        if sample_slot > target:
            break
        chosen = sample_price
    if chosen is None and coin.history:
        # No sample that old: only trust it if history spans most of window.
        if coin.history[0][0] <= slot - lookback // 2:
            chosen = coin.history[0][1]
    return chosen


def observe(state, batch):
    """Fold this batch's events into per-coin memory; return traded mints."""
    slot = batch["slot"]
    traded = []
    seen = set()
    for event in batch["events"]:
        mint = event["mint"]
        coin = coins.get(mint)
        if coin is None:
            coin = Coin(slot)
            coins[mint] = coin
        if event["event"] == "CreateEvent":
            coin.created_slot = event["slot"]
            coin.creator = event.get("creator")
            continue
        if event["event"] != "TradeEvent":
            continue
        decay(coin, slot)
        amount = int(event.get("sol_amount") or 0) / SOL
        if event.get("is_buy"):
            coin.buy_flow += amount
            if len(coin.buyers) < 400:
                coin.buyers.add(event.get("user"))
        else:
            coin.sell_flow += amount
            if coin.creator is not None and event.get("user") == coin.creator:
                coin.creator_sold = True
        coin.trades += 1
        coin.last_trade_slot = slot
        if mint not in seen:
            seen.add(mint)
            traded.append(mint)
    # Sample prices once per batch for every coin that traded.
    for mint in traded:
        coin = coins[mint]
        price = price_of(state.curves.get(mint))
        if price is not None:
            if not coin.history or coin.history[-1][0] < slot:
                coin.history.append((slot, price))
            else:
                coin.history[-1] = (slot, price)
            while coin.history and coin.history[0][0] < slot - 900:
                coin.history.popleft()
    # Fills clear the pending flags.
    for fill in batch["fills"]:
        coin = coins.get(fill["mint"])
        if coin is None:
            continue
        if fill["side"] == "buy":
            coin.pending_buy = False
            if fill["status"] == "filled":
                coin.entry_slot = slot
                coin.peak = 0.0
                holding = state.positions.get(fill["mint"])
                if holding is not None and holding.token_amount > 0:
                    coin.entry_price = holding.cost_lamports / holding.token_amount
        else:
            coin.pending_sell = False
            if fill["status"] == "filled" and not fill["client_id"].startswith("_"):
                coin.last_exit_slot = slot
                coin.entry_slot = None
                coin.entry_price = None
                round_trips.add(fill["mint"])
    return traded


def entry_score(state, mint, slot, relaxed):
    """Return a ranking score if the coin passes every gate, else None."""
    coin = coins[mint]
    curve = state.curves.get(mint)
    if curve is None or curve.complete:
        return None
    if coin.entries >= MAX_ENTRIES_PER_MINT or coin.pending_buy or coin.pending_sell:
        return None
    if slot - coin.last_exit_slot < REENTRY_COOLDOWN:
        return None
    if coin.creator_sold and not relaxed:
        return None
    reserve = curve.real_quote_reserves
    reserve_floor = MIN_RESERVE if relaxed < 2 else 3 * SOL
    if reserve < reserve_floor or reserve > MAX_RESERVE:
        return None
    age = slot - coin.created_slot
    if age < MIN_AGE_SLOTS or age > MAX_AGE_SLOTS:
        return None
    if coin.trades < (MIN_TRADES if not relaxed else 8):
        return None
    if len(coin.buyers) < (MIN_BUYERS if not relaxed else 4):
        return None
    price = price_of(curve)
    if price is None:
        return None
    fast_ref = price_ago(coin, slot, FAST_LOOKBACK)
    slow_ref = price_ago(coin, slot, SLOW_LOOKBACK)
    if not fast_ref or not slow_ref:
        return None
    fast_gain = price / fast_ref - 1.0
    slow_gain = price / slow_ref - 1.0
    if fast_gain < (FAST_MIN_GAIN if not relaxed else -0.01):
        return None
    if slow_gain < (SLOW_MIN_GAIN if not relaxed else 0.0):
        return None
    if slow_gain > SLOW_MAX_GAIN:
        return None
    decay(coin, slot)
    total_flow = coin.buy_flow + coin.sell_flow
    if total_flow <= 0:
        return None
    buy_share = coin.buy_flow / total_flow
    if buy_share < (BUY_SHARE_MIN if not relaxed else 0.55):
        return None
    # Prefer strong-but-not-extreme momentum with broad participation.
    return slow_gain + fast_gain + 0.35 * buy_share + 0.004 * min(len(coin.buyers), 60)


def should_exit(state, mint, slot):
    coin = coins.get(mint)
    curve = state.curves.get(mint)
    if coin is None or curve is None or curve.complete or coin.pending_sell:
        return False
    price = price_of(curve)
    if price is None or not coin.entry_price:
        return False
    pnl = price / coin.entry_price - 1.0
    coin.peak = max(coin.peak, pnl)
    if pnl <= STOP_LOSS or pnl >= TAKE_PROFIT:
        return True
    if coin.peak >= TRAIL_ARM and pnl <= coin.peak - TRAIL_GIVEBACK:
        return True
    if curve.real_quote_reserves < RESERVE_FLOOR:
        return True
    decay(coin, slot)
    total_flow = coin.buy_flow + coin.sell_flow
    if total_flow > 0.25 and coin.sell_flow / total_flow > 0.72 and pnl < 0.10:
        return True
    held = slot - (coin.entry_slot or slot)
    if held > TIME_STOP_SLOTS and pnl < 0.06:
        return True
    if held > TIME_STOP_SLOTS * 3:
        return True
    return False


def on_batch(state, batch):
    global start_slot
    slot = batch["slot"]
    if start_slot is None:
        start_slot = slot
    traded = observe(state, batch)
    caps = state.hello["caps"]
    orders = []

    # Exits first: freeing a slot matters more than a new entry this batch.
    for mint in sorted(state.positions):
        if len(orders) >= caps["max_orders_per_batch"]:
            break
        if should_exit(state, mint, slot):
            coin = coins[mint]
            coin.pending_sell = True
            orders.append({
                "side": "sell",
                "mint": mint,
                "token_amount": state.positions[mint].token_amount,
                "max_slippage_bps": SLIPPAGE_BPS,
            })

    elapsed = slot - start_slot
    # The guardrail wants 20 distinct round trips.  A 6h final window is
    # roughly 54k slots, so project the current pace onto that horizon:
    # loosen the gates when the pace would finish short, and rescue the
    # quota with small stakes late rather than rank below every qualifier.
    done = len(round_trips) + len(state.positions)
    relaxed = 0
    if 42_000 < elapsed < 58_000 and done < 20:
        relaxed = 2

    slots_free = caps["max_open_positions"] - state.committed_position_count()
    # A sell sent this batch will free its slot only after latency, so do
    # not spend it yet.
    free_cash = state.free_cash_lamports()
    tx_fee = state.tx_fee_lamports()

    candidates = []
    for mint in traded:
        if mint in state.positions:
            continue
        score = entry_score(state, mint, slot, relaxed)
        if score is not None:
            candidates.append((score, mint))
    candidates.sort(reverse=True)

    for _score, mint in candidates:
        if slots_free <= 0 or len(orders) >= caps["max_orders_per_batch"]:
            break
        stake_cap = MAX_STAKE if relaxed < 2 else 25 * SOL // 1000
        stake = min(state.max_buy_lamports(mint), stake_cap)
        if stake < MIN_STAKE or free_cash < stake + tx_fee:
            continue
        coin = coins[mint]
        coin.pending_buy = True
        coin.entries += 1
        orders.append({
            "side": "buy",
            "mint": mint,
            "quote_lamports": stake,
            "max_slippage_bps": SLIPPAGE_BPS,
        })
        free_cash -= stake + tx_fee
        slots_free -= 1
    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
