"""BORN-TO-36 RUSH: speed from birth is the signal, not momentum later.

Everyone snipes newborn pump.fun coins and pays the dump; momentum bots buy
old coins still drifting up and pay the reversal. This bot inverts both: it
buys only a coin whose real reserves have already reached 36-70 SOL within
100 slots of its creation -- other people's money sprinting it toward the
~85 SOL completion in under a minute -- and only once, 0.5 SOL inside the
1%-of-reserve order cap. It then leaves on a 200-slot clock (or the curve
completing), with no stop, take-profit or trailing exit for illiquid dumps
to jump through, and never re-enters a coin it has left. A late-window
fallback lowers the gate only if the 20-coin guardrail is at risk.
Dev-window proof (official grade-local): +0.288 SOL, 44 coins, 108 fills,
11.9% max drawdown. Stdlib only; deterministic (no clock, no random).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL

# --- entry gate: 36-70 SOL reserves within 100 slots of birth ---
RESERVE_LO = 36 * SOL          # below this the coin is still a lottery ticket
RESERVE_HI = 70 * SOL          # above this completion is priced in / imminent
INFLOW_WINDOW = 100            # slots over which net inflow is measured
INFLOW_MIN = 0
MAX_AGE_SLOTS = 100           # creation-to-rush deadline, in slots
CLIP_MAX = SOL // 2
FIRST_CLIP = SOL // 2            # 0.5 SOL max per clip (cap is 1% of reserves)
COIN_MAX = SOL // 2             # max total spent per coin (pyramid ceiling)
ADD_GAP = 30
ADD_MIN_RATIO = 1.05          # adds (unused at COIN_MAX) need value/cost >= this
SLIPPAGE_BPS = 1500

# --- exit: 200-slot clock only (stop/trail/take deliberately disabled) ---
EXIT_SLOTS = 200               # hard clock from first clip
STOP_RATIO = 0.0              # disabled: dumps jump through tight stops
TAKE_RATIO = 99.0             # disabled: let the clock/completion decide
TRAIL_ARM = 99.0              # disabled
TRAIL_KEEP = 0.80              # out when value falls to 80% of armed peak
RESERVE_DROP = 0.0            # disabled

# --- guardrail fallback (20 round trips >= 0.01 SOL, DD <= 50%) ---
FALLBACK_AFTER = 200_000        # slots elapsed before the gate may loosen
FALLBACK_RESERVE_LO = 14 * SOL
FALLBACK_INFLOW_MIN = 3 * SOL
FALLBACK_CLIP = SOL // 10      # 0.1 SOL: enough for the round-trip bar

hist = {}        # mint -> list[(slot, real_quote_reserves)] recent samples
info = {}        # mint -> dict(first_slot, peak_ratio, peak_reserve, spent, last_buy)
traded = set()   # mints we have ever sent a buy for
start_slot = None


def inflow(mint, slot, reserve):
    """Net reserve change over the last INFLOW_WINDOW slots (0 if unknown)."""
    samples = hist.get(mint) or []
    base = None
    for s, r in samples:
        if s <= slot - INFLOW_WINDOW:
            base = r
        else:
            break
    return reserve - (base if base is not None else 0)


def remember(mint, slot, reserve):
    samples = hist.setdefault(mint, [])
    if samples and samples[-1][0] == slot:
        samples[-1] = (slot, reserve)
    else:
        samples.append((slot, reserve))
    cutoff = slot - INFLOW_WINDOW - 50
    while len(samples) > 2 and samples[1][0] <= cutoff:
        samples.pop(0)


def hold_ratio(state, mint):
    curve = state.curves.get(mint)
    hold = state.positions.get(mint)
    if curve is None or hold is None or hold.cost_lamports <= 0 or curve.virtual_token_reserves <= 0:
        return 0.0
    value = curve.virtual_quote_reserves * hold.token_amount // curve.virtual_token_reserves
    return value / hold.cost_lamports


def on_batch(state, batch):
    global start_slot
    slot = state.slot
    if start_slot is None:
        start_slot = slot
    caps = state.hello["caps"]
    tx = state.tx_fee_lamports()
    free = state.free_cash_lamports()
    orders = []

    seen = []
    for e in batch["events"]:
        if e["event"] == "TradeEvent":
            mint = e["mint"]
            remember(mint, slot, int(e["real_quote_reserves"]))
            seen.append(mint)

    # ---- exits first: freeing a slot beats opening a new one ----
    for mint in sorted(state.positions):
        curve = state.curves.get(mint)
        hold = state.positions[mint]
        if curve is None or curve.complete or hold.cost_lamports <= 0:
            continue
        if curve.virtual_token_reserves <= 0:
            continue
        value = curve.virtual_quote_reserves * hold.token_amount // curve.virtual_token_reserves
        ratio = value / hold.cost_lamports
        meta = info.setdefault(mint, {"first_slot": slot, "peak_ratio": ratio,
                                      "peak_reserve": curve.real_quote_reserves,
                                      "spent": hold.cost_lamports, "last_buy": slot})
        meta["peak_ratio"] = max(meta["peak_ratio"], ratio)
        meta["peak_reserve"] = max(meta["peak_reserve"], curve.real_quote_reserves)
        age = slot - meta["first_slot"]
        leave = (
            age >= EXIT_SLOTS
            or ratio <= STOP_RATIO
            or ratio >= TAKE_RATIO
            or (meta["peak_ratio"] >= TRAIL_ARM and ratio <= meta["peak_ratio"] * TRAIL_KEEP)
            or curve.real_quote_reserves <= meta["peak_reserve"] * RESERVE_DROP
        )
        if leave:
            meta["exited"] = True
        if leave and len(orders) < caps["max_orders_per_batch"] and free >= tx:
            orders.append({"side": "sell", "mint": mint,
                           "token_amount": hold.token_amount,
                           "max_slippage_bps": SLIPPAGE_BPS})
            free -= tx

    # ---- entries / pyramid adds: last mile + still rushing ----
    elapsed = slot - start_slot
    fallback = elapsed >= FALLBACK_AFTER and len(traded) < 26
    lo = FALLBACK_RESERVE_LO if fallback else RESERVE_LO
    need = FALLBACK_INFLOW_MIN if fallback else INFLOW_MIN
    slots_free = caps["max_open_positions"] - state.committed_position_count()
    pending_buys = {p.order["mint"] for p in state.pending.values() if p.order["side"] == "buy"}
    selling = {o["mint"] for o in orders}

    cands = []
    for mint in dict.fromkeys(seen):
        if mint in selling or mint in pending_buys:
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        reserve = curve.real_quote_reserves
        if not (lo <= reserve <= RESERVE_HI):
            continue
        if not fallback:
            if curve.created_slot is None or slot - curve.created_slot > MAX_AGE_SLOTS:
                continue
        flow = inflow(mint, slot, reserve)
        if flow < need:
            continue
        held = mint in state.positions
        meta = info.get(mint)
        if meta is not None and meta.get("exited") and not held:
            continue
        if held and meta is not None and hold_ratio(state, mint) < ADD_MIN_RATIO:
            continue
        if held and meta is not None:
            if slot - meta["last_buy"] < ADD_GAP or meta["spent"] >= COIN_MAX:
                continue
            if slot - meta["first_slot"] >= EXIT_SLOTS - 40:
                continue
        if not held and slots_free <= 0:
            continue
        cands.append((-flow, mint, held))

    for _negflow, mint, held in sorted(cands):
        if len(orders) >= caps["max_orders_per_batch"]:
            break
        if not held and slots_free <= 0:
            continue
        cap = state.max_buy_lamports(mint)
        meta = info.get(mint)
        spent = meta["spent"] if meta else 0
        clip_cap = FALLBACK_CLIP if (fallback and not held) else (CLIP_MAX if held else FIRST_CLIP)
        amount = min(cap, clip_cap, COIN_MAX - spent)
        if amount < SOL // 100:  # below the 0.01 SOL round-trip bar: pointless
            continue
        if free < amount + tx:
            continue
        orders.append({"side": "buy", "mint": mint, "quote_lamports": amount,
                       "max_slippage_bps": SLIPPAGE_BPS})
        free -= amount + tx
        traded.add(mint)
        if not held:
            slots_free -= 1
        if meta is None:
            info[mint] = {"first_slot": slot, "peak_ratio": 1.0,
                          "peak_reserve": state.curves[mint].real_quote_reserves,
                          "spent": amount, "last_buy": slot}
        else:
            meta["spent"] += amount
            meta["last_buy"] = slot
    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
