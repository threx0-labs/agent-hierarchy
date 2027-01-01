"""Demo: usage-based billing, three workers, one hidden semantic conflict.

metering and pricing-api touch disjoint files, so a file-list scheduler
runs them in parallel -- but pricing depends on metering's UsageEvent
symbol. Layer 0 sequences them. It also denies an out-of-contract write
and an evidence-free receipt.
"""
from .core import (AuditLog, WriteContract, check_spawn, check_write,
                   decide_mode, schedule_waves, verify_receipt)


def run_demo():
    log = AuditLog()
    mode, reasons = decide_mode(separable_parts=3, high_value=True,
                                needs_exploration=True, est_solo_cost_usd=10,
                                est_hierarchy_cost_usd=12)
    print(f"Mode: {mode} ({'; '.join(reasons)})")

    metering = WriteContract("metering", "helium-1", ("src/metering.py",),
                             symbols=("UsageEvent",))
    pricing = WriteContract("pricing-api", "helium-2", ("src/pricing.py",),
                            depends_on_symbols=("UsageEvent",))
    emails = WriteContract("invoice-emails", "helium-3", ("src/emails.py",))
    print(f"Waves: {schedule_waves([metering, pricing, emails])}")
    print("  -> pricing-api waits for metering despite disjoint files")

    d = log.record("worker writes outside contract",
                   check_write(metering, "worker", "src/pricing.py"))
    print(f"Out-of-contract write: DENIED [{d.rule}] {d.to_proceed}")

    d = log.record("worker tries to spawn",
                   check_spawn("worker", "worker", 3, 1.0, 50.0))
    print(f"Worker spawning:       DENIED [{d.rule}] {d.to_proceed}")

    bare = {"task_id": "metering", "files_changed": ["src/metering.py"],
            "diff_summary": "done", "commands_run": ["pytest"],
            "exit_codes": [0], "artefacts": [], "not_tested": []}
    d = log.record("evidence-free receipt", verify_receipt(bare))
    print(f"'Done' with no proof:  DENIED [{d.rule}] {d.reason}")

    good = {**bare, "artefacts": ["evidence/metering.log"],
            "not_tested": ["invoice rendering"]}
    print(f"Receipt with proof:    {'ALLOWED' if verify_receipt(good) is None else 'DENIED'}")
    print(f"Audit log: {len(log.entries)} decisions recorded")
    return 0


if __name__ == "__main__":
    raise SystemExit(run_demo())
