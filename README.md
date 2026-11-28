# fairyctl

[![CI](https://github.com/AndreasScheicher/fairyctl/actions/workflows/ci.yml/badge.svg)](https://github.com/AndreasScheicher/fairyctl/actions/workflows/ci.yml)

Control and automate Hello Fairy Bluetooth LED lights from Python.

> **Early days.** Power, colour and preset commands are tested on real lights.
> Status notifications aren't decoded yet. See [docs/protocol.md](docs/protocol.md).

## Install

You need Python 3.11+ and a computer with Bluetooth LE.

```sh
git clone https://github.com/AndreasScheicher/fairyctl.git
cd fairyctl
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt    # then run it as: python -m fairyctl ...
# or, for development:
pip install -e ".[dev]"            # also installs a `fairyctl` command
```

## Usage

Find your light. Devices with "fairy" in their name are marked `*`:

```sh
fairyctl scan
```

Save its address so you don't have to pass `--address` every time:

```sh
export FAIRYCTL_ADDRESS=AA:BB:CC:DD:EE:FF        # PowerShell: $env:FAIRYCTL_ADDRESS = "..."
```

Then:

| Command                          | What it does                                    |
|----------------------------------|-------------------------------------------------|
| `fairyctl info`                  | Ask the light for its size and DIY support      |
| `fairyctl picture rainbow`       | Show a test picture on a 20×20 curtain          |
| `fairyctl animation heartbeat`   | Two-picture animation, played by the light      |
| `fairyctl on` / `off`            | Power on or off                                 |
| `fairyctl color 240 -s 80 -b 50` | Hue 0–359, saturation and brightness in percent |
| `fairyctl rgb 255 120 0`         | Colour from RGB, optional `-b` brightness       |
| `fairyctl preset 3 -b 70`        | Built-in preset 1–58                            |
| `fairyctl demo`                  | Cycle through some colours                      |
| `fairyctl listen -s 30`          | Print notifications from the light              |
| `fairyctl raw aa 02 01 01 -c`    | Send raw bytes (`-c` appends the checksum)      |

Every command prints the bytes it sends (`->`) and the replies it gets back
(`<-`). `raw` and `picture` ask for confirmation before sending unless you pass
`--yes`. `picture` takes `orientation` or `rainbow`, plus an optional
`--effect` such as `blink` or `loop_left`.
Run `fairyctl <command> --help` for all options.

## Using it from Python

```python
import asyncio

from fairyctl.device import Light
from fairyctl.drivers import hello_fairy as hf


async def main():
    async with Light("AA:BB:CC:DD:EE:FF", hf.WRITE_CHAR) as light:
        await light.send(hf.power(True))
        await light.send(hf.color(hue=30, saturation=600, brightness=800))


asyncio.run(main())
```

## Project layout

```
fairyctl/
  protocol.py              framing, checksums, notification parsing (no Bluetooth)
  device.py                scanning and connections via bleak
  drivers/hello_fairy.py   Hello Fairy UUIDs and packet builders
  patterns.py              test pictures and animations for 20x20 curtains
  cli.py                   the fairyctl command
scenes/                    lighting scenes (planned)
tests/                     pytest suite, runs without hardware
docs/protocol.md           protocol notes
```

## Development

```sh
pip install -e ".[dev]"
pytest
ruff check . && ruff format --check .
```

## Roadmap

1. Play around on a laptop ← *we are here*
2. Clean library with tests and CI
3. Always-on automation on a Raspberry Pi
4. Showcase docs

## License

MIT
