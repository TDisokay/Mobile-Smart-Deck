"""Read installed Steam apps from local manifests; no Steam login/API key needed."""
from functools import lru_cache
import os
from pathlib import Path
import re
import struct
import winreg


def read_vdf(path):
    text = Path(path).read_text(encoding='utf-8-sig', errors='replace')
    tokens = re.finditer(r'"((?:\\.|[^"\\])*)"|([{}])|(?://[^\n]*)', text)
    items = [token.group(2) if token.group(2) is not None else token.group(1).replace(r'\"', '"').replace('\\\\', '\\')
             for token in tokens if token.group(1) is not None or token.group(2) is not None]
    position = 0

    def object_(nested=False):
        nonlocal position
        result = {}
        while position < len(items):
            key = items[position]; position += 1
            if key == '}':
                if not nested: raise ValueError('Unexpected closing brace')
                return result
            if key == '{' or position >= len(items): raise ValueError('Invalid VDF')
            value = items[position]; position += 1
            if value == '{': value = object_(True)
            elif value == '}': raise ValueError('Missing VDF value')
            result[key] = value
        if nested: raise ValueError('Missing closing brace')
        return result
    return object_()


def steam_root():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam') as key:
            path = Path(winreg.QueryValueEx(key, 'SteamPath')[0])
            if (path / 'steamapps').is_dir(): return path
    except OSError:
        pass
    for variable in ('PROGRAMFILES(X86)', 'PROGRAMFILES'):
        path = Path(os.environ.get(variable, '')) / 'Steam'
        if (path / 'steamapps').is_dir(): return path
    return None


def library_paths(root):
    paths = [root]
    try:
        folders = read_vdf(root / 'steamapps/libraryfolders.vdf').get('libraryfolders', {})
        for key, value in folders.items():
            if key.isascii() and key.isdigit():
                raw = value.get('path') if isinstance(value, dict) else value
                if raw and Path(raw).is_dir(): paths.append(Path(raw))
    except (OSError, ValueError, AttributeError):
        pass
    return list(dict.fromkeys(path.resolve() for path in paths))


def installed_games(root=None):
    root = root or steam_root()
    if root is None: return []
    games = {}
    for library in library_paths(root):
        for manifest in (library / 'steamapps').glob('appmanifest_*.acf'):
            try:
                data = read_vdf(manifest)['AppState']
                appid = data['appid']
                name = data['name']
                if not appid.isascii() or not appid.isdigit() or appid == '228980': continue
                if manifest.stem != f'appmanifest_{appid}' or not int(data.get('StateFlags', '0')) & 4: continue
                common = (library / 'steamapps/common').resolve()
                folder = (common / data['installdir']).resolve()
                if not folder.is_relative_to(common) or not folder.is_dir(): continue
                # Bonus content has a manifest but is not a standalone game.
                if name.casefold().endswith(' bonus content'): continue
                games[appid] = {'appid': appid, 'name': name}
            except (OSError, ValueError, KeyError, TypeError):
                continue
    return sorted(games.values(), key=lambda game: game['name'].casefold())


def image_size(path):
    """Read only the image header to identify Steam's hashed portrait artwork."""
    with path.open('rb') as file:
        data = file.read(65536)
    if data.startswith(b'\x89PNG\r\n\x1a\n') and len(data) >= 24:
        return *struct.unpack('>II', data[16:24]), 'image/png'
    if data.startswith(b'\xff\xd8'):
        pos = 2
        while pos + 9 < len(data):
            if data[pos] != 255: break
            marker = data[pos + 1]; pos += 2
            if marker == 255: pos -= 1; continue
            if marker in (216, 217): continue
            length = int.from_bytes(data[pos:pos+2], 'big')
            if length < 2: break
            if marker in (192, 193, 194, 195, 197, 198, 199, 201, 202, 203, 205, 206, 207):
                height, width = struct.unpack('>HH', data[pos+3:pos+7])
                return width, height, 'image/jpeg'
            pos += length
    return None


@lru_cache(maxsize=512)
def cover_art(root, appid):
    cache = Path(root) / 'appcache/librarycache'
    candidates = list(cache.glob(f'{appid}_library_600x900.*'))
    folder = cache / appid
    if folder.is_dir():
        candidates += list(folder.glob('*/library_capsule.*'))[:20]
        candidates += list(folder.glob('*/library_600x900.*'))[:20]
        candidates += list(folder.iterdir())[:50]
    choices = []
    for path in candidates:
        try:
            if not path.is_file() or not path.resolve().is_relative_to(cache.resolve()): continue
            dimensions = image_size(path)
            if dimensions:
                width, height, mime = dimensions
                if width >= 200 and height > 0 and .5 <= width / height <= .8:
                    choices.append((width * height, str(path), mime))
        except (OSError, ValueError, struct.error):
            continue
    return max(choices)[1:] if choices else None
