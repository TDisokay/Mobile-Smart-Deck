"""Optional local configuration; process environment takes precedence."""
import json
import os
from pathlib import Path

ALLOWED_SETTINGS = {
    'DECK_CITY', 'DECK_LATITUDE', 'DECK_LONGITUDE', 'DECK_WEATHER_USER_AGENT',
    'DECK_OBS_PORT', 'DECK_OBS_PASSWORD', 'DECK_OBS_PATH', 'DECK_KRITA_PATH',
}


def load_settings(path=None):
    path = Path(path) if path else Path(__file__).with_name('config.local.json')
    if not path.exists():
        return
    try:
        settings = json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError) as exc:
        raise ValueError(f'Cannot read {path.name}: {exc}') from exc
    if not isinstance(settings, dict) or any(key not in ALLOWED_SETTINGS or not isinstance(value, str) for key, value in settings.items()):
        raise ValueError(f'{path.name} must contain supported setting names with string values; see config.example.json')
    for key, value in settings.items():
        if value:
            os.environ.setdefault(key, value if key == 'DECK_OBS_PASSWORD' else os.path.expandvars(value))
