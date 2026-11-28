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
- `fairyctl/drivers/hello_fairy.py`: brand-specific UUIDs, packet builders and value ranges
  for any Hello Fairy light. Code for any other brand goes in its own driver module.
- `fairyctl/drivers/hello_fairy_curtain.py`: curtain-only DIY pictures and animations,
  pure packet building plus the upload sequences with their pauses.
- `fairyctl/device.py`: bleak scanning and connection (`Light`, with `on_send`,
  `on_notification` and `send_steps`). Knows nothing about packet contents.
- `fairyctl/display.py`: async `show_picture` / `play_animation` on a connected `Light`,
  with the MTU check. Scripts (weather, tram, text) should build on this.
- `fairyctl/config.py`: reads `~/.config/fairyctl/config.toml` (`FAIRYCTL_CONFIG`
  overrides the path). Address order: `--address`, `FAIRYCTL_ADDRESS`, config file.
- `fairyctl/patterns.py`: built-in 20x20 test pictures and two-frame animations, as
  `grid[y][x]` of RGB tuples.
- `fairyctl/cli.py`: argparse CLI with the commands scan, info, on, off, color, rgb, preset,
  picture, demo, listen and raw.
- `scenes/`: placeholder for stage 3.
- `docs/protocol.md`: protocol notes with a confirmed/unconfirmed status for each part.
  Update it when hardware testing confirms or disproves something.

## Protocol status

- Confirmed on hardware: power, colour and preset packets, all with the same
  sum-mod-256 checksum, and ACKs, which echo the command byte (`aa 02 00 ac` for
  power, `aa 03 00 ad` for colour and preset).
- Also confirmed: the info request/reply (the owner's light is a 20x20 curtain, 400 LEDs,
  DIY type 3, firmware 4.7.2) and countdown notifications (`aa 04 04` + seconds, every 5 s).
- DIY picture upload (`D0`/`DA`, from fairycurtain's notes, MIT) works on this light.
  It doesn't need fairycurtain's setup packets (`AA 20 ...`, `AA 0C ...`, `AA AF ...`),
  so those are deliberately left out. Ask before adding them.
- Two-picture animation (`D7` slots, `DC` style, `D0` action `02`) copies a capture
  documented by hello_fairy_ble byte for byte. It works on this light (heartbeat and
  checker tested). hello_fairy_ble has no licence, so describe its findings in your own
  words and never copy its code.
- Not yet decoded: status notifications (`aa 01 ...`) and what most presets look like.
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
- Commits use the GitHub noreply address
  `56432089+AndreasScheicher@users.noreply.github.com` (set in the repo-local git config).
  Before committing, check `git config user.email` and stop if it is anything else.
  Never put a personal email address in files or commit metadata.
- Make small commits with clear messages. Never push without asking.
- **Never send unknown or experimental byte commands to real lights without asking first.**
  This includes running `raw`, `demo`, `color` or `preset` against hardware yourself.
