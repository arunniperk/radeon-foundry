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

For large projects, set the desktop context **before** starting the agent. The entire request counts: instructions, tool descriptions, previous turns and tool results. For example, an 85,138-token request requires a larger window than 32K or 64K. Choose 128K and leave room for output. Refresh the client’s limits using `context_length` in `GET /v1/models`. Check that the agent selected the loaded model; the catalogue also includes inactive models.

The `loaded` flag in the RF Core catalogue identifies the current model. Older installations may omit this flag. On these systems, check the selection in the desktop window. An exported agent key may only use the active model. Reload it after idle unload.

If a short request succeeds but the next turn fails, check for HTTP 400 (input length or request shape), 409 (model unavailable or busy), or 502/503 (worker interruption or load failure). An oversized request cannot be fixed by retrying the same body. Compact the chat or load a larger supported context. Never disable the desktop memory guard. For a streaming reply, HTTP 200 confirms that the stream started. Check for the final `[DONE]` event before treating it as complete.

Select **Export agent credentials** on the desktop and choose a private folder. Transfer the generated subfolder securely. Use `base-url.txt` for the OpenAI-compatible API base URL, `agent.key` as the bearer key, and `desktop.crt` as the trusted certificate. Keep TLS verification enabled. Use `/v1/models` and text chat completions with the active model ID. Revoke that agent separately in Server settings. Never share the desktop’s local service key.

### OpenCode on a Linux laptop

Load the model on the desktop first. For long coding sessions, start with Gemma Standard at 128K. Keep the exported folder private and outside your checkout. With OpenCode v2 and Python 3 installed, run these commands from the repository root, substituting your export directory.

```sh
python3 scripts/rf_lean.py --check ~/rf-agent-example
python3 scripts/rf_lean.py ~/rf-agent-example
```

The first command checks TLS and the catalogue without generating text. The second starts a standalone session with a separate user configuration. It references the exported key by path, reserves 8,192 tokens of input headroom and sets a 4,096-token output limit. Keep the export in place. Restart the launcher after changing context. Older servers without `loaded` default to Gemma if available. Match `/models` to the active desktop model and start a new chat if the previous one was oversized.

### Long-input checks on the RX 9070 XT

The workstation sent synthetic text through its own TLS LAN endpoint. These are successful retrieval examples with a tool definition present, temperature zero, and a 128K window. Each returned the exact reference and finished streaming. The reference was embedded halfway through the input. No tool was invoked. This covers the desktop server, not a physical laptop connection.

| Model | Input tokens | Fixture | Output budget |
|---|---:|---|---:|
| Qwen4 | 98,305 and 87,859 | Python text, reasoning off | 4,096 |
| Inkling 2 Mini | 86,122 | Random words | 1,024 |
| Gemma 4 | 97,953 | Python text, low reasoning | 4,096 |
| Cascade-3 | 86,283 | Random words | 1,024 |
| Qwen3.8 | 86,329 | Random words | 1,024 |
| Muse Glimmer | 87,486 | Python text, low reasoning | 4,096 |
| Mistral 5 Nano | 86,104 | Random words | 1,024 |

Qwen4 interrupted a second stream with 4,096-token prefill chunks. Both consecutive coding requests completed with 1,024-token chunks. Gemma Standard moved 14 expert layers to the CPU at 64K and 128K, passing additional 44,088- and 86,088-token checks. Muse missed the randomized reference at the original settings; low reasoning with a 3,072-token budget passed at 86,687 tokens. These checks do not establish maximum capacity or general recall accuracy.
