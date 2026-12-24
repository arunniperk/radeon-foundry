---
name: Lightweight GPU compatibility report
about: Report a fixed 512-token reference test or a separate adaptive diagnostic
title: '[Reference] GPU / tier / backend'
---

### Configuration

- GPU, GFX target, VRAM, desktop or laptop, AC and cooling mode:
- CPU, RAM, Linux kernel, driver and HIP or Vulkan version:
- Foundry commit, engine revision, managed or external, engine SHA-256:
- Tier, protocol, model SHA-256, layers, context, batch, microbatch, Flash Attention:
- Other GPU activity, cache state and any changes:

### Reviewed evidence

Paste the output of `python3 -B validate_report.py REPORT.json`. Include the reviewed `report.json` in a JSON code block or attach it. Report failures separately. Include launch count, checks, thermal warnings and whether this is an independent reproduction. Adaptive completions within a launch do not count as separate launches.

- [ ] I reviewed the report for personal information and consent to public display of these measurements.
- [ ] I have excluded private prompts, raw logs, credentials, device serials, hostnames and local paths.
