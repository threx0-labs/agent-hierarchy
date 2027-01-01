"""agent-hierarchy / Layer 0 — deterministic policy kernel for coding agents."""
from .core import (AuditLog, Denial, WriteContract, check_spawn, check_write,
                   conflicts, decide_mode, is_hub, schedule_waves, verify_receipt)

__version__ = "0.1.0"
__all__ = ["AuditLog", "Denial", "WriteContract", "check_spawn", "check_write",
           "conflicts", "decide_mode", "is_hub", "schedule_waves", "verify_receipt"]
