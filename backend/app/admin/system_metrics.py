"""Métricas de sistema (CPU, memoria, uptime) para el panel admin."""
from __future__ import annotations

import os
import sys
import time

_START = time.time()


def collect_system_metrics() -> dict:
    cpu_percent = None
    memory_mb = None
    memory_percent = None
    try:
        import psutil
        cpu_percent = psutil.cpu_percent(interval=0.1)
        mem = psutil.virtual_memory()
        memory_mb = round(mem.used / (1024 * 1024), 1)
        memory_percent = mem.percent
    except ImportError:
        pass
    except Exception:
        pass

    return {
        "uptime_seconds": int(time.time() - _START),
        "cpu_percent": cpu_percent,
        "memory_used_mb": memory_mb,
        "memory_percent": memory_percent,
        "pid": os.getpid(),
        "python_version": sys.version.split()[0],
    }
