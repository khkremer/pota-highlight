# pota-highlight

Highlights Parks on the Air activators in WSJT-X's Band Activity window:

| Color | Meaning |
|-------|---------|
| red   | the station is spotted as a POTA activator (or is in `extra_calls`) |
| blue  | ... and the park is not in your hunted-parks list yet |

It polls the POTA activator spot feed every 90 s and listens for WSJT-X
decodes over UDP. When an activator goes QRT, or WSJT-X changes band,
the highlight is removed again.

Optionally, when you log a QSO with a spotted activator, it sends the QSO to
your logger with the park added (see [Logging POTA QSOs](#logging-pota-qsos)).

Started as `samples/hightlight_pota.py` in a fork of
[py-wsjtx](https://github.com/bmo/py-wsjtx). The pieces of that library it
needs are vendored in `src/pota_highlight/wsjtx/` (MIT license).

## Requirements

- Linux with systemd, Python 3.11+ and `python3-venv` (`sudo apt install python3-venv`)
- WSJT-X: *Settings > Reporting > UDP Server* set to the address/port in the
  config (default multicast `224.0.0.1:2237`), with *Accept UDP requests* enabled
- WSJT-X can run on other machines on the LAN too; highlights go back to
  whichever host sent the decode. With multicast, tick the LAN interface (not
  just loopback) under *Outgoing interfaces*. Instances are told apart by id and
  host, so two machines may both use the same `--rig-name`.

## Install / upgrade

```sh
git clone https://github.com/khkremer/pota-highlight.git ~/pota-highlight
~/pota-highlight/deploy/install.sh
```

The script:

1. creates a virtualenv in `~/.local/share/pota-highlight/venv` and installs the app
2. copies `config.example.toml` to `~/.config/pota-highlight/config.toml` (only if missing) and validates it
3. installs and starts the `pota-highlight` systemd service (asks for sudo)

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

To tell new parks (blue) from ones you have already worked (red), you
provide a JSON list of the park references you have hunted:

```json
["US-0001", "US-1642", "CA-0109"]
```

The path is `[parks] hunted_file` in the config (default
`~/tmp/myHuntedParks.json`). The file is reloaded automatically when it
changes; no restart needed. Without it, everything is highlighted red.

To create it, sign in at [pota.app](https://pota.app), click your call sign
in the upper right corner, choose *My Stats*, and use *Export CSV (My Hunted
Parks)*. This downloads a file named `hunter_parks….csv`. Then take its
`Reference` column into a JSON list:

```sh
python3 -c 'import csv, json, sys; json.dump([r["Reference"] for r in csv.DictReader(open(sys.argv[1])) if r.get("Reference")], sys.stdout)' \
    ~/Downloads/hunter_parks.csv > ~/tmp/myHuntedParks.json
```

Download and convert it again now and then, so new parks you hunt turn red.
If you download it on another computer, copy the JSON file to the machine
running pota-highlight (for example with `scp`).

### Logging POTA QSOs

With `[logger] address` set, every QSO WSJT-X logs with a spotted activator is
sent to that logger in N1MM's UDP format (RUMlogNG reads it; so do several
others), with the park added: `SIG=POTA`, `SIG_INFO` and `QTH` set to the
park, `STATE` from the park's location, and `[POTA US-0001 US-ME Park name]`
in front of the comment, the same fields a QSO logged from the POTA web page
gets.
Everything WSJT-X put in the record (grid, reports, FT4 submode, ...) is kept.

- It works whether WSJT-X logs automatically or you confirm the Log QSO dialog.
  WSJT-X's own log file is not changed.
- QSOs with anyone else are not sent. Import the WSJT-X log as before; RUMlogNG
  skips the POTA QSOs it already has, so the copy with the park stays.
- A spot still counts for `grace` seconds (default 30 min) after it left the
  feed, since activators often post QRT right after the last QSO.
- A two-fer (one spot per park in the feed) is logged as one QSO per park.
- Only the spots left after the mode filters are used, so an activator whose
  only spot is on an excluded mode (CW, SSB by default) is not recognized.
- UDP has no acknowledgement. Each send is logged (`journalctl -u pota-highlight`),
  but if the logger is not running the QSO is simply lost; the WSJT-X import
  still brings it in, without the park.

`tools/rumlog_test.py` sends one test QSO, to check that the logger accepts
contacts from this machine: `python3 tools/rumlog_test.py --host 192.168.1.10` (the logger's address).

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

## License

MIT, see [LICENSE](LICENSE). The vendored py-wsjtx code in
`src/pota_highlight/wsjtx/` is MIT-licensed by Brian Moran; see its own `LICENSE`.
