# armada-stress

Load test for overclock tuning (`armada-overclock-tune`). It loads the GPU
through Vulkan compute, the CPU through one pinned thread per core, or both,
and checks every result:

- The GPU's first pass is replayed for a sample of workgroups on the CPU,
  which runs the same integer and memory work. Later passes must match the
  first bit for bit, including the float work, which only the GPU computes.
- Each CPU thread repeats a fixed integer and floating-point chain and
  compares it with the value computed before the clocks were raised.
- Two GPU passes are queued at a time, so the GPU stays loaded while one is
  checked.
- `SIGTERM` ends the run early and still reports the result so far.
- A pass is sent as many short submissions. The kernel resets the GPU when a
  single one runs for about a second, even at stock clocks.
- A pass that does not finish within 8 seconds counts as a hang.

```
armada-stress gpu|cpu|both --seconds N [--cpus LIST]
```

It prints one JSON object with a result per part, including `rate`, the passes
per second, which tuning compares to measure the gain over stock. Exit status: 0 passed,
1 wrong result, 2 could not run, 3 GPU hang or lost device.

Software Vulkan drivers are skipped, since they would load the CPU instead;
`ARMADA_STRESS_ALLOW_CPU_DEVICE=1` allows them for testing off the device.
Building with `-DARMADA_STRESS_FAULT_FIRST`, `_LATER` or `_CPU` corrupts a
result on purpose, to check that each failure is reported.
