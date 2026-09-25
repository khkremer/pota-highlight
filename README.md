# pota-highlight

Highlights Parks on the Air activators in WSJT-X's Band Activity window:

| Color | Meaning |
|-------|---------|
| red   | the station is spotted as a POTA activator (or is in `extra_calls`) |
| blue  | ... and the park is not in your hunted-parks list yet |

It polls the POTA activator spot feed every 90 s and listens for WSJT-X
decodes over UDP. When an activator goes QRT, or WSJT-X changes band,
the highlight is removed again.

Started as `samples/hightlight_pota.py` in a fork of
[py-wsjtx](https://github.com/bmo/py-wsjtx). The pieces of that library it
needs are vendored in `src/pota_highlight/wsjtx/` (MIT license).

## Requirements

- Linux with systemd, Python 3.11+ and `python3-venv` (`sudo apt install python3-venv`)
- WSJT-X: *Settings > Reporting > UDP Server* set to the address/port in the
  config (default multicast `224.0.0.1:2237`), with *Accept UDP requests* enabled

## Install / upgrade

```sh
git clone <this repo> ~/pota-highlight
~/pota-highlight/deploy/install.sh
```

The script:

1. creates a virtualenv in `~/.local/share/pota-highlight/venv` and installs the app
2. copies `config.example.toml` to `~/.config/pota-highlight/config.toml` (only if missing) and validates it
3. stops the old `py-wsjtx` screen session, if one is running
4. installs and starts the `pota-highlight` systemd service (asks for sudo)

To upgrade, `git pull` and run `deploy/install.sh` again. `deploy/uninstall.sh`
removes the service and the virtualenv but keeps the config.

## Operating it

```sh
systemctl status pota-highlight
journalctl -u pota-highlight -f          # live log
sudo systemctl restart pota-highlight    # after editing the config
```

The service starts at boot once the network is up. It is restarted 15 s after
any crash, and the app exits deliberately when either of its threads dies or
stops responding, so a failure turns into a restart and not a silently
idle process. A bad config (exit code 2) is not retried; fix it and restart.

### Hunted parks

`~/tmp/myHuntedParks.json` is a JSON list of park references already worked,
as written by `POTA_UploadHuntedParks.py`. It is reloaded automatically when it
changes; no restart needed. Without it, everything is highlighted red.

## Command line

```
pota-highlight [-c CONFIG] [-d] [--check | --once]
  -c, --config  config file (default ~/.config/pota-highlight/config.toml, if present)
  -d, --debug   log every packet and highlight decision
  --check       validate the config and exit
  --once        fetch spots once, print them with their needed status, and exit
```

To debug interactively, stop the service first so the two don't both answer
WSJT-X: `sudo systemctl stop pota-highlight; ~/.local/share/pota-highlight/venv/bin/pota-highlight -d`.

## Development

```sh
python3 -m venv .venv && .venv/bin/pip install -e .
.venv/bin/python -m unittest discover -s tests
```

The tests need no network. `tests/test_highlighter.py` runs the listener
against a fake WSJT-X on loopback.
