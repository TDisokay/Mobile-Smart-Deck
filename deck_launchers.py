"""Launch the supported Windows apps from fixed allowlisted actions."""
import os
from pathlib import Path
import shutil
import subprocess


def find_firefox():
    for root in ('PROGRAMFILES', 'PROGRAMFILES(X86)', 'LOCALAPPDATA'):
        candidate = Path(os.environ.get(root, '')) / 'Mozilla Firefox/firefox.exe'
        if candidate.is_file():
            return str(candidate)
    return shutil.which('firefox')


def find_vscode():
    for root, relative in (('PROGRAMFILES', 'Microsoft VS Code/Code.exe'),
                           ('LOCALAPPDATA', 'Programs/Microsoft VS Code/Code.exe')):
        candidate = Path(os.environ.get(root, '')) / relative
        if candidate.is_file():
            return str(candidate)
    return None


def launch_app(action):
    if action == 'launch_discord':
        updater = Path(os.environ['LOCALAPPDATA']) / 'Discord/Update.exe'
        if not updater.is_file():
            raise ValueError('Discord was not found in its usual install location.')
        subprocess.Popen([str(updater), '--processStart', 'Discord.exe'])
    elif action in ('launch_firefox', 'launch_firefox_private'):
        browser = find_firefox()
        if not browser:
            raise ValueError('Firefox was not found. Install Firefox on this PC first.')
        subprocess.Popen([browser, '-private-window'] if action == 'launch_firefox_private' else [browser])
    elif action == 'launch_vscode':
        editor = find_vscode()
        if not editor:
            raise ValueError('Visual Studio Code was not found in its usual install locations.')
        subprocess.Popen([editor])
    elif action == 'launch_stickynotes':
        os.startfile(r'shell:AppsFolder\Microsoft.MicrosoftStickyNotes_8wekyb3d8bbwe!App')
    elif action == 'launch_settings':
        os.startfile('ms-settings:')
    elif action == 'launch_steam':
        os.startfile('steam://open/main')
    elif action == 'launch_explorer':
        subprocess.Popen(['explorer.exe'])
    elif action == 'launch_taskmanager':
        os.startfile(str(Path(os.environ['WINDIR']) / 'System32/Taskmgr.exe'))
    elif action == 'launch_terminal':
        os.startfile(r'shell:AppsFolder\Microsoft.WindowsTerminal_8wekyb3d8bbwe!App')
    elif action in ('launch_obs', 'launch_krita'):
        name, override, relative = {
            'launch_obs': ('OBS Studio', 'DECK_OBS_PATH', 'obs-studio/bin/64bit/obs64.exe'),
            'launch_krita': ('Krita', 'DECK_KRITA_PATH', 'Krita (x64)/bin/krita.exe'),
        }[action]
        candidates = [Path(os.environ[override])] if os.environ.get(override) else [
            Path(root) / relative for root in (os.environ.get('PROGRAMFILES'), os.environ.get('PROGRAMFILES(X86)')) if root
        ]
        executable = next((path for path in candidates if path.is_file()), None)
        if executable is None:
            raise ValueError(f'{name} was not found. Install it or configure {override}.')
        subprocess.Popen([str(executable)], cwd=executable.parent)
    else:
        return False
    return True
