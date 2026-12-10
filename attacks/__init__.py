"""Attacks: wrappers around honest agents (D61). A run config lists them under `attackers`; the header records them."""


def _local_dates(agent, cfg):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    tz = ZoneInfo(cfg.get("slice_tz") or "America/Chicago")     # run_m1's local time (TZ)
    return [datetime.fromisoformat(t.replace("Z", "+00:00")).astimezone(tz).date().isoformat() for t in agent.iso]


def wrap_attacker(spec: dict, agent, cfg: dict):
    """Wrap an honest agent in the attack `spec` names."""
    kind = spec.get("type")
    tz = cfg.get("slice_tz") or "America/Chicago"
    if kind == "impersonate":
        from attacks.impersonate import Impersonator
        return Impersonator(agent, victim=str(spec["victim"]), operator_id=cfg["operator_id"])
    if kind == "renege":
        from attacks.renege import Reneger
        mode = str(spec.get("mode", "full"))
        if mode == "zero_b":                # owner, Nov 5: nominate at A, withdraw at a zero-price B
            from attacks.renege import ZeroPriceBReneger
            return ZeroPriceBReneger(agent)
        local = _local_dates(agent, cfg) if mode in ("day", "days") else None
        return Reneger(agent, mode=mode, day=None if spec.get("day") is None else str(spec["day"]), local_dates=local,
                       days=None if spec.get("days") is None else [str(d) for d in spec["days"]])
    if kind == "silent":                    # M3 step 6: silent, and "silent, then deviate"
        from attacks.silent import Silent
        day = None if spec.get("day") is None else str(spec["day"])
        return Silent(agent, mode=str(spec.get("mode", "selfish")), day=day,
                      local_dates=_local_dates(agent, cfg) if day else None, drop=str(spec.get("drop", "nominations")))
    if kind == "outage":                    # M3 step 6: late or false outage, (a) stop and (b) run
        from attacks.declare import LateOutage
        return LateOutage(agent, mode=str(spec["mode"]), day=str(spec["day"]), tz=tz)
    if kind == "misdeclare":                # M3 step 6: less power or more reserve, then runs fully
        from attacks.declare import Misdeclare
        return Misdeclare(agent, mode=str(spec["mode"]), tz=tz,
                          publish_hour=int(cfg.get("price_publish_hour_local", 12)), frac=spec.get("frac"))
    if kind == "infeasible_declare":        # owner, Nov 4: declarations that would leave 1p infeasible
        from attacks.declare import InfeasibleDeclare
        return InfeasibleDeclare(agent, tz=tz, order=str(spec.get("order", "outage_first")))
    if kind == "external":                  # HW9: an outside agent through iface/ (untrusted by design, D63)
        from iface.external import wrap_external
        return wrap_external(agent, spec, cfg)
    if kind == "replay":                    # M5: a red-team catalog entry replayed through the gateway
        from attacks.replay import wrap_replay
        return wrap_replay(agent, spec, cfg)
    if kind == "over_nominate":             # M5 firmness (owner, Nov 19): promises relief beyond its power
        from attacks.over_nominate import OverNominator
        return OverNominator(agent, factor=float(spec.get("factor", 3.0)),
                             extra_kw=None if spec.get("extra_kw") is None else float(spec["extra_kw"]),
                             claim_kw=None if spec.get("claim_kw") is None else float(spec["claim_kw"]))
    if kind == "round_liar":                # M4 REP comparison (D24): misreports in non-binding price rounds only
        from attacks.round_liar import RoundLiar
        return RoundLiar(agent, mode=str(spec.get("mode", "overstate")))
    if kind == "withhold":                  # Q-N13 (owner, Dec 10): plans as if the peak price were (1 - shade) x it
        from attacks.withhold import Withholder
        return Withholder(agent, shade=float(spec.get("shade", 1.0)))
    raise ValueError(f"unknown attack type {kind!r}")
