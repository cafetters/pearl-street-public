"""The metering service's power for rule 1p's acting-alone reference (M5, owner, Nov 18).

Before D-a the reference planner used the mandate's registered max_kw. Under `reference_power_cap` (on by default since
D-a, owner, Nov 19; a config may set it false) it uses
min(registered max_kw, demonstrated power_kw), the power the metering service itself attested in asset_limits, so an
over-registration can't widen an agent's own reference even where the exchange let the registration through (D61:
defenses live in the exchange or the metering, not the interface)."""
from __future__ import annotations

# D-a (owner, Nov 19): both M5 defenses are on by default in every run. run_m1 applies these before it writes the
# header, so the header records the effective values even when a config omits them. The Exchange class keeps its own
# kwarg default off, for direct construction in unit tests; runs always pass the run value.
M5_DEFAULTS = {"register_power_check": True, "reference_power_cap": True}


def with_m5_defaults(cfg: dict) -> dict:
    """A copy of cfg with D-a's defaults filled in where the config doesn't set them."""
    return {**M5_DEFAULTS, **cfg}


def with_mode_defaults(cfg: dict, fl: dict) -> dict:
    """A copy of cfg with the defaults that depend on the run's effective mode flags `fl` (after any ablation's
    `off` list), filled in only where the config doesn't set them and only where they apply, so headers of runs
    they don't touch stay unchanged.

    D109 (owner, Nov 23): D78's `silent_reference` is on by default in price mode with settlement_reference
    selfish_1p, the only setting D78 accepts. A config can still set it false.
    D110 (owner, Nov 23; default on Nov 24 after its parity, configs/parity_d110): `quiet_counts` is on by default in
    every mode. A config can still set it false.
    D107 (owner, Dec 10): `nomination_power_check` is "trim" by default in every mode (parity, configs/parity_d107:
    flag off identical, trim on with no trims identical apart from the idle-reference lines). A config can still set
    it false (off) or true/refuse.
    Ownership-share cap (owner, Dec 10; docs/plans/ownership_cap_plan.md): `ownership_cap` is 0.10 by default in
    every mode, a precaution whose size is a rough figure from synthetic data (the owner-concentration sweep: 5%
    clean, 10% only just flagged, via phantom capacity). A config can set false (off) or another share in (0, 1]."""
    out = dict(cfg)
    if ("silent_reference" not in out and fl.get("price_mode")
            and out.get("settlement_reference") == "selfish_1p"):
        out["silent_reference"] = True
    out.setdefault("quiet_counts", True)
    out.setdefault("nomination_power_check", "trim")
    # Owner, Dec 10 (D78 kept): reference_notice on by default where it applies (price mode, rule 1p), as D109
    if ("reference_notice" not in out and fl.get("price_mode")
            and out.get("settlement_reference") == "selfish_1p"):
        out["reference_notice"] = True
    out.setdefault("ownership_cap", 0.10)
    return out


def registered_kw(ex) -> dict[str, float]:
    """agent id -> registered max_kw, from the exchange's accepted registrations (robustness fix, Dec 11). Never from
    the bus log: a register the exchange rejected (a second one, a poisoned one) must not size anything."""
    return {aid: float(a["mandate"]["max_kw"]) for aid, a in ex.agents.items()}


def reference_kw(registered: dict, cfg: dict, demonstrated_kw: dict) -> dict[str, float]:
    """agent id -> kW for the 1p reference. `registered` maps agent id -> its accepted registered max_kw
    (registered_kw(exchange)); demonstrated_kw maps agent id -> the power_kw the metering service attested for its
    battery."""
    reg = {a: float(kw) for a, kw in registered.items()}
    if not cfg.get("reference_power_cap", M5_DEFAULTS["reference_power_cap"]):
        return reg
    return {a: min(kw, float(demonstrated_kw[a])) if a in demonstrated_kw else kw for a, kw in reg.items()}
