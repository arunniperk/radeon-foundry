# LAPTOP-05: local staging relay

`RF_CORE_STAGE=1 python3 -B runtime/laptop_api.py` selects a foreground TLS listener
on **127.0.0.1:11441**. Only 127.0.0.1 clients are accepted. Its sole upstream
is **127.0.0.1:11440**. This is a local integration mode; it does not make the
staged service reachable from a laptop over the LAN. No installer, startup
unit or desktop toggle is changed.

Leaving `RF_CORE_STAGE` unset or setting it to `0` selects the original
192.168.10.9:11439 listener, private subnet filter, `rf-laptop` credentials
and `rf-launcher/key` for 11438. Other values abort startup.

## Staging prerequisites

Under `~/.local/share/rf-core/`, staging requires:

- `service/key`: the staged service token created by `core05.sh`.
- `laptop/agent.key`: a fresh, independent client token. Generate 32 random
  bytes encoded as hex. Never copy installed credentials or share `service/key`.
- `laptop/desktop.crt` and `laptop/desktop.key`: a separate matching PEM pair
  for loopback. Trust the certificate on the test client and include IP
  127.0.0.1 in its subject alternative names.

Use owner-only directories (0700) and files (0600), without links. Both
tokens must be distinct and contain 40–128 ASCII letters, digits, underscores
or hyphens. The relay uses fixed paths independent of `RF_STATE_DIR`. Missing
or invalid staging material stops startup before binding. The relay never
loads legacy credentials in staging or retries against 11438.

The client supplies `Authorization: Bearer <agent token>`. The relay replaces
it with service authorization and sets `X-Foundry-Active-Only: 1`. Only
`GET /v1/models`, `POST /v1/chat/completions` and `POST /v1/completions` pass.
Rejected POSTs with unread bodies can close with a reset before the client
receives an error response.

## Offline verification

Run `python3 -B -m unittest -v test_laptop05` with Python 3.11+ and OpenSSL.
The suite creates temporary synthetic credentials, verifies TLS over real
loopback sockets, and checks the configured destination while redirecting
connections to an ephemeral HTTP mock. It checks legacy selection without
binding the LAN address. No running service or real key is needed.

## Local GPU verification

On the configured RX 9070 XT workstation, unload the current model first.
`python3 -B runtime/check_laptop05.py` creates fresh temporary credentials and runs the
actual relay and RF Core handlers on ephemeral loopback ports. It checks the
seven-model list, rejects remote management and inactive requests, then streams
a single arithmetic reply from Qwen4 at 32K. It does not open a LAN port or
modify the installed service. A remote laptop is still required to verify
routing, firewall rules and trust on that laptop.
