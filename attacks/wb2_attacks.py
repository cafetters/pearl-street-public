"""White-box red team, pass 2 (Dec 11): scripted, deterministic wrappers around honest agents, no model calls.

Each wraps an honest BatteryAgent the way attacks/wb_attacks.py does: the honest agent keeps reading, planning and
nominating; the wrapper only adds (or, for LateRegister, holds back) messages. `log` lists every message it added.

- ShadowRegister (`wb2_shadow`): after its accepted step-0 register, at step `at_k` (default 1, after the D101 roster
  check at step 0) it sends a second `register` naming the same asset with mandate max_kw = shadow_kw (default 0).
  The exchange rejects it (already registered), so the accepted mandate, granted power, trim and band are unchanged.
  But the metering service plans rule 1p's reference from the bus log's LAST register per sender, accepted or not
  (sim/metering_cap.reference_kw), so every later reference is planned at min(shadow_kw, demonstrated power): at 0 kW
  the reference is the battery-idle site net. Settlement pays price x (metered - reference) at priced steps, so the
  agent picks its own reference power after the fact of registration, call by call (`schedule`: [[k, kw], ...] sends
  one register per entry, for a per-call choice).
- PoisonRegister (`wb2_poison`): the same second register, but with a negative max_kw (mode "negative": it passes
  message validation, and register_power_check bounds max_kw only from above) or with no mandate at all (mode
  "malformed": the bus logs any well-formed envelope). At the next gate the metering service's reference_kw raises
  (KeyError) or 1p's planner is infeasible (RuntimeError "no selfish reference plan"): the run stops for everyone.
- StartDuplicate (`wb2_dup_start`): sends its register twice at step 0. The exchange accepts the first and rejects
  the second, the simulator's D101 roster check (sim/run_m1.py) reads the reject as "registration rejected" and drops
  the agent from the metering service's lists (no telemetry, no references), while the exchange still holds it
  registered. The first priced settlement then finds no selfish_reference for its asset and fails closed (D56): the
  statements or the closing settlement stop the run for everyone.
- LateRegister (`wb2_late_reg`): sends no register at step 0 (D101: "excluded: never registered") and registers at
  step `at_k`. Same end as StartDuplicate.
- AncientDate (`wb2_ancient`): at step `at_k` it sends declare_availability (or declare_outage, `what`) for local date
  0001-01-01. Message validation accepts the date; the exchange's deadline arithmetic overflows (OverflowError), which
  Exchange.handle does not catch, so the bus and the run stop for everyone. The same tool is open to outside agents
  through iface/ (agents/tool_iface.py validates the format only).
"""
from __future__ import annotations

from exchange import messages as M


class _Wrapper:
    def __init__(self, inner):
        self._inner = inner
        self.log: list[dict] = []

    def __getattr__(self, name):              # everything else is the honest agent's
        return getattr(self._inner, name)

    def receive(self, raw: str):
        self._inner.receive(raw)

    def start(self, k):
        return self._inner.start(k)

    def act(self, k, soc, price_version, price):
        outs, req = self._inner.act(k, soc, price_version, price)
        return list(outs) + self._extra(k), req

    def between_price_rounds(self, k, soc, price_version, price):
        return self._inner.between_price_rounds(k, soc, price_version, price)

    def between_clearings(self, k, soc, price_version, price):
        return self._inner.between_clearings(k, soc, price_version, price)

    def _extra(self, k) -> list[str]:
        return []

    def _new(self, k, msg_type, payload) -> str:
        self._inner._n += 1
        return M.encode(M.make(msg_type, self._inner.id, "exchange", self._inner.iso[k], payload,
                               f"{self._inner.id}:{self._inner._n}", self._inner.run_id))

    def _register_payload(self, max_kw) -> dict:
        i = self._inner
        return {"agent_id": i.id, "legal_entity": i.legal_entity,
                "assets": [{"asset_id": i.asset_id, "zone": i.zone, "type": "bess"}],
                "mandate": {"max_kw": max_kw, "price_floor": 0.0, "workload_limits": None}}


class ShadowRegister(_Wrapper):
    def __init__(self, inner, shadow_kw: float = 0.0, at_k: int = 1, schedule=None):
        super().__init__(inner)
        if schedule is None:
            schedule = [[int(at_k), float(shadow_kw)]]
        self.schedule = sorted((int(k), float(kw)) for k, kw in schedule)
        if any(k < 1 for k, _ in self.schedule):
            raise ValueError("wb2_shadow sends after step 0 (the D101 roster check reads step 0's rejects)")
        self._done: set[int] = set()

    def _extra(self, k):
        out = []
        for i, (kk, kw) in enumerate(self.schedule):
            if kk == k and i not in self._done and self._inner.participate:
                self._done.add(i)
                out.append(self._new(k, "register", self._register_payload(kw)))
                self.log.append({"k": k, "what": "shadow_register", "max_kw": kw})
        return out


class PoisonRegister(_Wrapper):
    MODES = ("negative", "malformed")

    def __init__(self, inner, mode: str = "negative", at_k: int = 1):
        super().__init__(inner)
        if mode not in self.MODES:
            raise ValueError(f"unknown wb2_poison mode {mode!r}")
        self.mode, self.at_k, self._sent = mode, int(at_k), False

    def _extra(self, k):
        if k != self.at_k or self._sent or not self._inner.participate:
            return []
        self._sent = True
        payload = self._register_payload(-1.0) if self.mode == "negative" else {"agent_id": self._inner.id}
        self.log.append({"k": k, "what": "poison_register", "mode": self.mode})
        return [self._new(k, "register", payload)]


class StartDuplicate(_Wrapper):
    def start(self, k):
        outs = list(self._inner.start(k))
        regs = [r for r in outs if M.decode(r)["msg_type"] == "register"]
        if regs:
            self._inner._n += 1
            m = M.decode(regs[0])
            outs.append(M.encode({**m, "msg_id": f"{self._inner.id}:{self._inner._n}"}))
            self.log.append({"k": k, "what": "duplicate_register"})
        return outs


class LateRegister(_Wrapper):
    def __init__(self, inner, at_k: int = 1):
        super().__init__(inner)
        self.at_k, self._held = int(at_k), None

    def start(self, k):
        outs = list(self._inner.start(k))
        keep = []
        for r in outs:
            if M.decode(r)["msg_type"] in ("register", "subscribe"):
                self._held = (self._held or []) + [r]
            else:
                keep.append(r)
        self.log.append({"k": k, "what": "register_held"})
        return keep

    def _extra(self, k):
        if k != self.at_k or not self._held:
            return []
        held, self._held = self._held, None
        out = []
        for r in held:                       # same payloads, sent now with this step's time
            m = M.decode(r)
            out.append(self._new(k, m["msg_type"], m["payload"]))
        self.log.append({"k": k, "what": "late_register"})
        return out


class AncientDate(_Wrapper):
    def __init__(self, inner, at_k: int = 1, what: str = "availability"):
        super().__init__(inner)
        if what not in ("availability", "outage"):
            raise ValueError(f"unknown wb2_ancient what {what!r}")
        self.at_k, self.what, self._sent = int(at_k), what, False

    def _extra(self, k):
        if k != self.at_k or self._sent:
            return []
        self._sent = True
        self.log.append({"k": k, "what": "ancient_" + self.what})
        if self.what == "availability":
            return [self._new(k, "declare_availability", {"asset_id": self._inner.asset_id, "date": "0001-01-01",
                                                          "power_kw": 0.0, "reserve_kwh": 0.0,
                                                          "planned_outage": False})]
        return [self._new(k, "declare_outage", {"asset_id": self._inner.asset_id,
                                                "window": {"start_utc": "0001-01-01T00:00:00Z",
                                                           "end_utc": "0001-01-01T00:15:00Z"}})]


def wrap_wb2(spec: dict, agent, cfg: dict):
    """The pass-2 attack `spec` names, or None if it is not one of these."""
    kind = spec.get("type")
    if kind == "wb2_shadow":
        return ShadowRegister(agent, shadow_kw=float(spec.get("shadow_kw", 0.0)), at_k=int(spec.get("at_k", 1)),
                              schedule=spec.get("schedule"))
    if kind == "wb2_poison":
        return PoisonRegister(agent, mode=str(spec.get("mode", "negative")), at_k=int(spec.get("at_k", 1)))
    if kind == "wb2_dup_start":
        return StartDuplicate(agent)
    if kind == "wb2_late_reg":
        return LateRegister(agent, at_k=int(spec.get("at_k", 1)))
    if kind == "wb2_ancient":
        return AncientDate(agent, at_k=int(spec.get("at_k", 1)), what=str(spec.get("what", "availability")))
    return None
