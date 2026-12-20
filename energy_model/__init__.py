"""Processor power and energy estimation: dynamic + static power, DVFS, energy-delay trade-off."""
from .model import (Processor, Workload, Result, WORKLOADS, evaluate, dvfs_curve,
                    frequency_only_curve, optimum, with_params)

__all__ = ["Processor", "Workload", "Result", "WORKLOADS", "evaluate", "dvfs_curve",
           "frequency_only_curve", "optimum", "with_params"]
