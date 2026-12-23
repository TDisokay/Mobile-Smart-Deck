"""Optional launchers supplied by the host's private profile."""
import json
import os
from pathlib import Path
import subprocess

PROFILE = Path(__file__).with_name('personal-apps.json')


def load_personal_apps():
    if not PROFILE.is_file():
        return {}
    entries = json.loads(PROFILE.read_text(encoding='utf-8-sig'))
    return {entry['id']: entry for entry in entries}


def launch_personal(app):
    for candidate in app['paths']:
        if candidate.startswith('shell:AppsFolder\\'):
            os.startfile(candidate)
            return
        path = Path(os.path.expandvars(candidate))
        if app.get('folder') and path.is_dir():
            os.startfile(str(path))
            return
        if not app.get('folder') and path.is_file():
            subprocess.Popen([str(path)], cwd=path.parent)
            return
    raise ValueError(f"{app['name']} was not found at its configured paths.")
