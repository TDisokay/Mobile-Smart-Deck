# Mobile Smart Deck

Control a Windows PC from a phone or tablet on your home network. Built with Flask, Socket.IO, and a browser interface with five themes.

Maintained by [TDisokay](https://github.com/TDisokay). Forked from [Feartheyc/Mobile-Smart-Deck](https://github.com/Feartheyc/Mobile-Smart-Deck); the original MIT license is preserved.

## Features

- Dashboard with CPU, RAM, NVIDIA GPU utilization, configurable local weather, and Windows media controls.
- Master volume, mute, and playback-device selection.
- App launchers and a searchable library of installed Steam games.
- Discord keybind buttons and a shortcut to voice settings.
- Lock, sleep, restart, and shutdown with confirmation.
- PIN pairing, reconnect handling, and layouts intended for tablets.

## Requirements

The host needs Windows 10 or 11, Python 3.12, and an interactive signed-in Windows session. Your phone or tablet needs a browser and network access to the PC. App launchers require the corresponding apps to be installed. GPU utilization requires NVIDIA's `nvidia-smi`; other GPUs show no reading. Weather needs internet access; PC controls use the local network.

## Install and pair

```powershell
git clone https://github.com/TDisokay/Mobile-Smart-Deck.git
cd Mobile-Smart-Deck
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\start_deck.cmd
```

On the PC, open `http://localhost:5000/pairing-code` to see the PIN. Run `ipconfig` to find your PC's local IPv4 address, then open `http://YOUR-PC-IP:5000` on the tablet and enter that PIN. Allow Python through Windows Firewall on your private home network if prompted. The PIN page is accessible only from the PC.

Paired browsers are remembered for 30 days. Keep `.deck-access.json` private: it holds the PIN and session secret. To reset pairing, run the command below and restart the deck:

```powershell
.\.venv\Scripts\python.exe deck_access.py --reset
```

For quicker access, use your browser's home-screen shortcut option if available. Shortcut options and standalone display depend on your browser and operating system. You can also bookmark the dashboard.

## Local configuration

Copy `config.example.json` to `config.local.json`, then edit the copy and restart the server. The local file is ignored by Git. All values are strings; leave an optional app path empty to keep automatic detection. Environment variables override the file. Windows paths in JSON need doubled backslashes, for example `"D:\\Apps\\OBS Studio\\bin\\64bit\\obs64.exe"`. `%LOCALAPPDATA%` and other environment variables in paths are expanded.

| Setting | Purpose |
| --- | --- |
| `DECK_CITY` | Display name for your weather location |
| `DECK_LATITUDE`, `DECK_LONGITUDE` | Latitude and longitude for your weather location |
| `DECK_WEATHER_USER_AGENT` | Identifying app/contact string for MET Norway |
| `DECK_OBS_PORT` | OBS WebSocket port, normally 4455 |
| `DECK_OBS_PASSWORD` | OBS WebSocket password, stored locally |
| `DECK_OBS_PATH`, `DECK_KRITA_PATH` | Optional executable paths for custom installs |

Set both coordinates to enable weather and choose a city label; changing the label alone does not change the forecast location. Weather uses the configured coordinates rather than detecting your device's location.

Weather uses MET Norway with Open-Meteo as a fallback. It checks every ten minutes, respects provider cache expiry, and retries failed updates after one minute. The last successful estimate survives server restarts for up to six hours and is marked cached during outages. Temperatures are forecast-based estimates.

## Controls and limitations

Start media on the PC before using playback controls. Seeking depends on the active app supporting the Windows media session API. Audio device changes affect the default system and multimedia outputs; applications with fixed outputs may need separate configuration.

In Discord's desktop app, configure F15 for Toggle Mute and F16 for Toggle Deafen. F17 is sent by the screen button, but Discord may not offer a suitable action. Leave Discord's keybind editing page before testing. Voice Settings opens Discord directly. These buttons send commands; they do not read Discord's mute, deafen, or sharing state.

Steam games are discovered from local library manifests, without an API key. The header refresh reloads the dashboard and library. Some games may show launch or update prompts on the PC.

Power actions require confirmation. Save your work before restart or shutdown. Wake a sleeping PC manually; the tablet reconnects after the server becomes available. Background startup happens after Windows sign-in.

## Start automatically

First verify `start_deck.cmd` works. Then install the current-user login task:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install-startup.ps1
```

This creates or replaces a task named **Smart Deck**, using the current project location. It runs hidden, 20 seconds after login, with three retries. If you move the project, run the installer again. To remove the task, run the same command with `-Remove` appended. Windows policy may require permission to register scheduled tasks.

For a manual hidden start, double-click `start_deck.vbs`. The launcher prevents duplicate instances in the same Windows session. Diagnostic logs are `deck.log`, `deck-error.log`, and `deck-startup.log`; they are ignored by Git.

## Development

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Tests mock launch and power commands; they do not shut down the PC. The GitHub workflow runs these checks on Windows with Python 3.12.

| Location | Responsibility |
| --- | --- |
| `app.py` | HTTP routes, Socket.IO commands, and background tasks |
| `deck_access.py`, `deck_config.py` | Pairing credentials and local configuration |
| `deck_audio.py`, `deck_power.py` | Windows audio and power controls |
| `deck_steam.py`, `deck_weather.py` | Steam discovery and cached weather |
| `templates/` | Page structure |
| `static/deck.js` | Controls and connection handling |
| `static/style.css`, `static/themes.css`, `static/theme.js` | Layout and themes |
| `scripts/` | Optional Windows setup tools |
| `tests/` | Automated checks |

Keep credentials, logs, virtual environments, caches, and local configuration out of commits. See [CONTRIBUTING.md](CONTRIBUTING.md) for review guidance.

## Security and licensing

Use a trusted home network. The default HTTP connection is unencrypted; do not expose port 5000 to the public internet or forward it through your router. Pairing is intended for local use and does not replace secure remote access infrastructure. See [SECURITY.md](SECURITY.md).

Project code is MIT licensed; see [LICENSE](LICENSE). Third-party assets and services retain their respective rights; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## OBS recording

In OBS Studio, open **Tools > WebSocket Server Settings**, enable the server, and keep password authentication enabled. Copy the port and password into `config.local.json` and restart Smart Deck. The deck connects to OBS on the same PC. See the [OBS Remote Control Guide](https://obsproject.com/kb/remote-control-guide).

Use the OBS tab to start, pause, resume, or stop and save a recording. The tab shows the recording state and buttons for scenes from your active OBS scene collection. Set up sources, audio tracks, and the output folder in OBS before recording.

Keep any optional personal launcher profile in `personal-apps.json` and its icons in `static/personal/`. Both are ignored by Git. A profile is a JSON array of entries with `id`, `name`, `icon`, and `paths`. Use `"folder": true` to open a folder. Only install profiles you trust.
