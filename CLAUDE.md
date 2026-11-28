# fairyctl

A Python library and CLI for controlling and automating Hello Fairy Bluetooth LED
lights. This is a personal hobby project and portfolio piece in a public repo
(github.com/AndreasScheicher/fairyctl). Aim for clean, readable code, tests and
good docs, and avoid over-engineering.

## Roadmap

1. **Play on the laptop.** We are here. The CLI works, the protocol is partly verified.
2. Clean up into a library with tests and CI.
3. Always-on automation on a Raspberry Pi that auto-updates from a `stable` branch.
4. Showcase docs.

## Layout

- `fairyctl/protocol.py`: pure framing, checksum, hex helpers and notification parsing.
  **No Bluetooth imports.** Everything here must be testable without hardware.
- `fairyctl/drivers/hello_fairy.py`: brand-specific UUIDs, packet builders and value ranges.
  Code for any other brand of light goes in its own driver module.
- `fairyctl/device.py`: bleak scanning and connection. Knows nothing about packet contents.
- `fairyctl/cli.py`: argparse CLI with the commands scan, on, off, color, rgb, preset,
  demo, listen and raw.
- `scenes/`: placeholder for stage 3.
- `docs/protocol.md`: protocol notes with a confirmed/unconfirmed status for each part.
  Update it when hardware testing confirms or disproves something.

## Protocol status

- Confirmed on hardware: power packets, colour packets (including their checksum), and
  ACKs, which echo the command byte (`aa 02 00 ac` for power, `aa 03 00 ad` for colour).
- Presets are **not** tested yet. Their checksum is still the single constant
  `COLOR_PRESET_CHECKSUM` in the driver, and the tests that depend on it are marked
  `@pytest.mark.unconfirmed`.
- The `AA <cmd> <len> <payload> <checksum>` frame is inferred, not documented anywhere,
  but every packet seen so far fits it.
- Reconnecting right after a command usually times out once on Windows. `Light.connect`
  retries this, so a retry warning is expected.

## Development

```
uv venv; uv pip install -e ".[dev]"    # `;` because Windows PowerShell 5.1 has no `&&`
pytest
ruff check . && ruff format --check .
```

CI (`.github/workflows/ci.yml`) runs ruff and pytest on Python 3.11 (oldest supported) and 3.14 (newest).

## Rules

- Personal project, separate from the owner's employer. Never add anything work-related.
- Config and secrets live outside the repo in `~/.config/fairyctl/`. Never commit them.
  For now the light address comes from `--address` or `FAIRYCTL_ADDRESS`.
- Commits use the GitHub noreply address
  `56432089+AndreasScheicher@users.noreply.github.com` (set in the repo-local git config).
  Before committing, check `git config user.email` and stop if it is anything else.
  Never put a personal email address in files or commit metadata.
- Make small commits with clear messages. Never push without asking.
- **Never send unknown or experimental byte commands to real lights without asking first.**
  This includes running `raw`, `demo`, `color` or `preset` against hardware yourself.
