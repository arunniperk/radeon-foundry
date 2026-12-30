# RF Connect · two computers, one model library

Choose **Local** on the desktop or **Remote Client** on the laptop. Server is a setting within Local. Only the desktop needs models, inference engines and the Radeon GPU.

## Desktop

1. Open Radeon Foundry → Local → **Open Control Center**. Select **Settings → Server settings**. LAN Access is off until you enable it. Only the server panel owns the LAN connection; minimize it to keep sharing.
2. Choose the desktop’s private IPv4 on your trusted home network. Turn on **LAN Access**, then **Start server** (TCP 11442 by default). Keep this panel open or minimized. Closing it stops sharing.
3. Load a model locally. Click **New code**. Each code lasts two minutes and works once. Treat the PIN, QR image and pairing link as secrets.

The startup chooser closes after selection. Return to it through **Settings → Change startup mode**, **RF Connect** in the remote window or `radeon-foundry connect`. A missing remote profile restores the chooser.

### Optional Open WebUI

Select **Settings → Open WebUI**. The app opens a separate sandboxed desktop window at the chosen local port (default 3000). An existing instance keeps its own configuration and lifecycle. If the port is free, Radeon Foundry can launch an existing `~/.local/share/rf-webui/bin/open-webui` installation with local RF Core, authentication and offline mode. It uses `~/.local/share/rf-chat` for its local data and stops that instance when its window closes. The installer does not bundle Open WebUI. Classic and Design Lab remain under **Settings → Other workspaces**.

## Linux laptop (x86-64)

Install the same Radeon Foundry package on both computers. Open Radeon Foundry → **Remote Client**. There is no need to install a separate app or local inference tools.

1. Choose **Discover via mDNS** or enter the desktop IPv4 and port manually. Click **Check fingerprint**. Compare the entire SHA-256 fingerprint against the desktop before checking the box and entering the eight-digit PIN. Alternatively paste the trusted pairing text or scan a saved QR PNG. There is no webcam requirement.
2. Click **Pair device**, then **Check server** to verify its identity, active model, free VRAM and switching permission. Select **Launch saved remote**. To test, ask `What is 17 × 23? Answer only the number.` Expect `391`. Check the remote GPU and token metrics during generation.
3. By default paired devices use the active model. Grant **Allow model switching** per device on the desktop to load another model. Switching affects everyone. Devices cannot install models or shut down RF Core. Revoke a lost laptop on the desktop; Forget only removes the laptop’s saved entry.

The client retries status after a disconnect. Resend interrupted prompts manually. The FIFO allows eight outstanding requests total, two per device and a 60-second queue wait. Retry HTTP 429 later. The server only accepts clients on its own private IPv4 subnet. For discovery allow UDP 5353 multicast. If discovery fails, try the manual address and check guest Wi-Fi isolation. Restrict firewall exceptions to your trusted LAN; never forward the port to the internet. Pair again after an address or certificate change.

## External coding agent

Select **Export agent credentials** on the desktop and choose a private folder. Transfer the generated subfolder securely. Use `base-url.txt` for the OpenAI-compatible API base URL, `agent.key` as the bearer key, and `desktop.crt` as the trusted certificate. Keep TLS verification enabled. Use `/v1/models` and text chat completions with the active model ID. Revoke that agent separately in Server settings. Never share the desktop’s local service key.
