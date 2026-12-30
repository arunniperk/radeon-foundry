# Radeon Foundry Control Center • local preview

The desktop selector shows a snapshot. The model service reads the PCI identity, available system RAM and whole-board VRAM again after releasing the old engine and taking the GPU lock. A running model keeps its settings. The seven model budgets in `auto_resources.py` are estimates for this workstation, with a separate 2 GiB OS allowance. The current GPU allowlist is the RX 9070 XT at 0d:00.0. If a profile cannot fit, loading stops. Context is never silently reduced.

## Coding from the laptop

1. On the desktop, load the model and enable laptop access in Control Center. This is a session service. The monitor and WebUI remain local. The normal idle unload still applies after 15 minutes.
2. Transfer only `desktop.crt` and `agent.key` from `~/.local/share/rf-laptop/` privately to the laptop. Never transfer `desktop.key` or the desktop launcher key. Configure the agent to trust the certificate for this endpoint, keeping TLS verification on.
3. Choose an OpenAI-compatible chat provider with base URL `https://192.168.10.9:11439/v1`, bearer key from `agent.key`, and the active desktop model ID (e.g. `qwen4-35b`). For agents without custom certificate support, use a trusted local adapter. No Responses API or tool-calling conversion is provided.
4. Test from the laptop on the same LAN. HTTP 409 means select the model again on the desktop. HTTP 429 means another request is in progress. Stop laptop access when finished.

The listener is bound to the workstation's current private IPv4 address and permits clients from 192.168.10.0/24 with the separate key. No router or firewall configuration was changed. Reserve the address in DHCP if needed. Address changes require updating the binding, displayed URL and certificate. The service is installed on this machine only; the repository contains no credentials.
