"""Withholding attacker (Q-N13, owner Dec 10: owner concentration, track b, price manipulation). Report only.

Wraps an honest agent. Every `peak_price` it receives reaches the honest agent with each step's price multiplied by
(1 - shade). The honest agent therefore plans, nominates and runs as if the peak price were lower:
  - shade 1: as if the price were $0, so it offers no response at all;
  - shade 0.5: as if the price were half.
Every message it sends is the honest agent's, and it delivers what it nominates. So no rule is broken: no imbalance,
no void, nothing for the meter to catch. This is withholding (economic withholding). A coalition uses it to keep the
zone's price high, so that its other members are paid more for what they do deliver.

Only the agent's own view of the price changes. The exchange settles on the posted price (rule 1p, against its own
reference), so pay is unchanged for whatever is metered. Nothing else is touched: the rho and centre shift of the
proximal term, and every other message, arrive unchanged. `log` lists every price message it shaded.
"""
from __future__ import annotations

from exchange import messages as M


class Withholder:
    def __init__(self, inner, shade: float = 1.0):
        shade = float(shade)
        if not 0.0 < shade <= 1.0:
            raise ValueError("shade must be in (0, 1]: 1 plans as if the peak price were $0")
        self._inner, self.shade = inner, shade
        self.log: list[dict] = []

    def __getattr__(self, name):               # everything else is the honest agent's
        return getattr(self._inner, name)

    def receive(self, raw: str):
        try:
            m = M.decode(raw)
        except ValueError:
            self._inner.receive(raw)
            return
        if m.get("msg_type") != "peak_price" or not isinstance(m.get("payload"), dict):
            self._inner.receive(raw)
            return
        p = m["payload"]
        posted = [float(v) for v in p.get("price_usd_mwh") or []]
        seen = [round(v * (1.0 - self.shade), 6) for v in posted]
        self.log.append({"call_id": p.get("call_id"), "final": bool(p.get("final")), "steps": len(posted),
                         "posted_sum_usd_mwh": sum(posted), "seen_sum_usd_mwh": sum(seen)})
        self._inner.receive(M.encode({**m, "payload": {**p, "price_usd_mwh": seen}}))
