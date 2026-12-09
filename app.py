from flask import Flask, render_template, request, session, jsonify, abort, send_file
from flask_socketio import SocketIO, emit, disconnect
from collections import deque
from datetime import timedelta
from werkzeug.security import check_password_hash
from deck_config import load_settings
from deck_access import load_credentials
from deck_audio import audio_state, control_audio
from deck_power import POWER_ACTIONS, execute_power
from deck_steam import installed_games, steam_root, cover_art
from deck_weather import WeatherClient
import secrets
import asyncio
import base64
import math
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time
import psutil
import pyautogui
from winsdk.windows.media.control import GlobalSystemMediaTransportControlsSessionManager
import winsdk.windows.storage.streams as streams

load_settings()
app = Flask(__name__)
credentials = load_credentials()
app.secret_key = credentials['secret']
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Strict',
                  PERMANENT_SESSION_LIFETIME=timedelta(days=30), MAX_CONTENT_LENGTH=4096)
app.config['TEMPLATES_AUTO_RELOAD'] = True
socketio = SocketIO(app, async_mode='threading')
held_ptt = set()
ptt_expiry = {}
ptt_lock = threading.Lock()
weather_client = WeatherClient(cache_path=Path(__file__).with_name('.weather-cache.json'))
weather_state = weather_client.snapshot(stale=True)
pair_attempts = deque()
pair_lock = threading.Lock()
power_lock = threading.Lock()
power_pending = {}



def find_voicemod():
    for root in ('PROGRAMFILES', 'PROGRAMFILES(X86)', 'LOCALAPPDATA'):
        for relative in ('Voicemod V3/Voicemod.exe', 'Voicemod/VoicemodDesktop.exe', 'Voicemod/Voicemod.exe'):
            path = Path(os.environ.get(root, '')) / relative
            if path.is_file():
                return str(path)
    return None


def run_power(operation, sid):
    socketio.sleep(0.5)  # Let the confirmation acknowledgement reach the tablet first.
    try:
        execute_power(operation)
    except Exception:
        app.logger.exception('Power action failed')
        socketio.emit('command_error', {'message': 'Windows could not complete that power action.'}, to=sid)


def paired():
    return session.get('paired') is True


@app.after_request
def response_headers(response):
    response.headers['Cache-Control'] = 'no-store' if not request.path.startswith('/static/') else 'no-cache'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Referrer-Policy'] = 'same-origin'
    return response


@app.route('/pairing-code')
def pairing_code():
    if request.remote_addr not in ('127.0.0.1', '::1'):
        abort(403)
    return render_template('pairing_code.html', pin=credentials['pin'])


@app.route('/api/pair', methods=['POST'])
def pair():
    origin = request.headers.get('Origin')
    if request.headers.get('X-Deck-Request') != '1' or (origin and origin != request.host_url.rstrip('/')):
        abort(403)
    with pair_lock:
        now = time.monotonic()
        while pair_attempts and pair_attempts[0][0] < now - 60:
            pair_attempts.popleft()
        ip = request.remote_addr
        if sum(item[1] == ip for item in pair_attempts) >= 5 or len(pair_attempts) >= 30:
            return jsonify(ok=False, message='Too many attempts. Wait one minute and try again.'), 429
        pair_attempts.append((now, ip))
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return jsonify(ok=False, message='Invalid pairing request.'), 400
    pin = payload.get('pin')
    if not isinstance(pin, str) or len(pin) != 6 or not pin.isascii() or not pin.isdigit() or not check_password_hash(credentials['pin_hash'], pin):
        return jsonify(ok=False, message='Incorrect PIN.'), 401
    session.clear()
    session['paired'] = True
    session.permanent = True
    return jsonify(ok=True)


@app.route('/api/session')
def session_status():
    return jsonify(paired=paired())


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


async def media_session():
    manager = await GlobalSystemMediaTransportControlsSessionManager.request_async()
    return manager.get_current_session()


async def get_media_info():
    empty = dict(cover_art='', track_pos=0, track_dur=0, title='No active media', artist='', playing=False, can_seek=False, has_media=False)
    try:
        session = await media_session()
        if not session:
            return empty
        timeline = session.get_timeline_properties()
        playback = session.get_playback_info()
        info = await session.try_get_media_properties_async()
        art = ''
        if info.thumbnail:
            stream = await info.thumbnail.open_read_async()
            reader = streams.DataReader(stream)
            try:
                await reader.load_async(stream.size)
                buffer = reader.read_buffer(reader.unconsumed_buffer_length)
                art = 'data:image/jpeg;base64,' + base64.b64encode(bytes(buffer)).decode('ascii')
            finally:
                reader.close()
                stream.close()
        return dict(cover_art=art, track_pos=timeline.position.total_seconds(),
                    track_dur=timeline.end_time.total_seconds(), title=info.title or 'Untitled media',
                    artist=info.artist or '', playing=int(playback.playback_status) == 4,
                    can_seek=playback.controls.is_playback_position_enabled, has_media=True)
    except Exception as exc:
        app.logger.debug('Media unavailable: %s', exc)
        return empty


async def control_media(action, position=None):
    session = await media_session()
    if not session:
        raise ValueError('Start music or a video on your PC first.')
    if action == 'media_seek':
        timeline = session.get_timeline_properties()
        position = float(position)
        if not math.isfinite(position):
            raise ValueError('Invalid seek position.')
        position = max(timeline.start_time.total_seconds(), min(position, timeline.end_time.total_seconds()))
        success = await session.try_change_playback_position_async(int(position * 10_000_000))
    else:
        method = {'media_play': session.try_toggle_play_pause_async,
                  'media_next': session.try_skip_next_async,
                  'media_prev': session.try_skip_previous_async}[action]
        success = await method()
    if not success:
        raise ValueError('The active media app does not support this control.')


def background_data_fetch():
    # Weather has its own cache so slow requests never block controls or PC stats.
    while True:
        try:
            # Keep GPU polling hidden when launched in the background.
            result = subprocess.run(
                ['nvidia-smi', '--query-gpu=utilization.gpu', '--format=csv,noheader,nounits'],
                capture_output=True, text=True, timeout=2, check=True,
                creationflags=subprocess.CREATE_NO_WINDOW)
            gpu = round(float(result.stdout.splitlines()[0].strip()))
        except Exception:
            gpu = None
        data = dict(cpu=psutil.cpu_percent(), ram=psutil.virtual_memory().percent, gpu=gpu)
        try:
            data.update(asyncio.run(get_media_info()))
            socketio.emit('update_ui', data)
        except Exception:
            app.logger.exception('Stats refresh failed; retrying')
        socketio.sleep(1)


def audio_loop():
    while True:
        try:
            state = audio_state()
        except Exception:
            state = {'available': False}
        socketio.emit('audio', state)
        socketio.sleep(2)


def ptt_watchdog():
    while True:
        with ptt_lock:
            expired = {sid for sid in held_ptt if ptt_expiry.get(sid, 0) < time.monotonic()}
            if expired:
                held_ptt.difference_update(expired)
                for sid in expired:
                    ptt_expiry.pop(sid, None)
                if not held_ptt:
                    pyautogui.keyUp('f18')
        socketio.sleep(1)


def weather_loop():
    global weather_state
    while True:
        weather_state = weather_client.refresh()
        socketio.emit('weather', weather_state)
        socketio.sleep(60 if weather_state['temp'] is None or weather_state.get('stale') else 600)


@socketio.on('connect')
def connected(auth=None):
    if not paired():
        return False
    emit('weather', weather_state)


@socketio.on('sync_state')
def sync_state():
    if not paired():
        disconnect()
        return {'ok': False}
    emit('weather', weather_state)
    try:
        emit('audio', audio_state())
    except Exception:
        emit('audio', {'available': False})
    return {'ok': True}


@socketio.on('button_pressed')
def handle_button(payload):
    if not paired():
        disconnect()
        return {'ok': False, 'message': 'Pair this device first.'}
    try:
        if not isinstance(payload, (str, dict)):
            raise ValueError('Invalid command.')
        action = payload if isinstance(payload, str) else payload.get('action')
        if action == 'power_prepare':
            operation = payload.get('operation') if isinstance(payload, dict) else None
            if operation not in POWER_ACTIONS:
                raise ValueError('Unknown power action.')
            token = secrets.token_urlsafe(32)
            with power_lock:
                power_pending[request.sid] = (token, operation, time.monotonic() + 30)
            title, message = POWER_ACTIONS[operation]
            return {'ok': True, 'token': token, 'title': title, 'message': message}
        elif action == 'power_cancel':
            with power_lock:
                power_pending.pop(request.sid, None)
        elif action == 'power_execute':
            with power_lock:
                pending = power_pending.pop(request.sid, None)
            token = payload.get('token') if isinstance(payload, dict) else None
            if not pending or not isinstance(token, str) or not secrets.compare_digest(pending[0], token) or pending[2] < time.monotonic():
                raise ValueError('Confirmation expired. Choose the power action again.')
            socketio.start_background_task(run_power, pending[1], request.sid)
        elif action == 'launch_voicemod':
            executable = find_voicemod()
            if not executable:
                raise ValueError('Voicemod is not installed in a usual Windows location.')
            subprocess.Popen([executable])
        elif action == 'steam_launch':
            appid = payload.get('appid') if isinstance(payload, dict) else None
            if not isinstance(appid, str) or not appid.isascii() or not appid.isdigit() or appid not in {game['appid'] for game in installed_games()}:
                raise ValueError('That game is no longer installed. Refresh the Steam library.')
            os.startfile(f'steam://rungameid/{appid}')
        elif action in ('audio_volume', 'audio_mute', 'audio_output'):
            if not isinstance(payload, dict):
                raise ValueError('Invalid audio command.')
            state = control_audio(action, payload)
            socketio.emit('audio', state)
            return {'ok': True, 'audio': state}
        elif action == 'launch_discord':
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
        elif action == 'launch_pcmanager':
            os.startfile(r'shell:AppsFolder\Microsoft.MicrosoftPCManager_8wekyb3d8bbwe!App')
        elif action == 'launch_stickynotes':
            os.startfile(r'shell:AppsFolder\Microsoft.MicrosoftStickyNotes_8wekyb3d8bbwe!App')
        elif action == 'launch_settings':
            os.startfile('ms-settings:')
        elif action in ('launch_vortex', 'launch_riot'):
            paths = ([Path(os.environ.get('DECK_VORTEX_PATH', r'D:\Vortex\Vortex.exe')),
                      Path(os.environ['PROGRAMFILES']) / 'Black Tree Gaming Ltd/Vortex/Vortex.exe',
                      Path(os.environ['LOCALAPPDATA']) / 'Programs/Vortex/Vortex.exe']
                     if action == 'launch_vortex' else
                     [Path(os.environ.get('DECK_RIOT_PATH', r'C:\Riot Games\Riot Client\RiotClientServices.exe')),
                      Path(r'D:\Riot Games\Riot Client\RiotClientServices.exe')])
            executable = next((path for path in paths if path.is_file()), None)
            if executable is None:
                raise ValueError('Vortex was not found.' if action == 'launch_vortex' else 'Riot Client was not found.')
            subprocess.Popen([str(executable)])
        elif action == 'launch_limusic':
            player = Path(os.environ.get('DECK_LIMUSIC_PATH', str(Path(os.environ['LOCALAPPDATA']) / 'limusic/limusic-app.exe')))
            if not player.is_file():
                raise ValueError('Limusic was not found in its usual install location.')
            subprocess.Popen([str(player)])
        elif action == 'launch_steam':
            os.startfile('steam://open/main')
        elif action == 'launch_explorer':
            subprocess.Popen(['explorer.exe'])
        elif action == 'launch_foundry_assets':
            folder = Path(os.environ.get('DECK_FOUNDRY_ASSETS', str(Path(os.environ['LOCALAPPDATA']) / 'FoundryVTT/Data/assets')))
            if not folder.is_dir():
                raise ValueError('The Foundry assets folder was not found.')
            os.startfile(str(folder))
        elif action == 'launch_taskmanager':
            os.startfile(str(Path(os.environ['WINDIR']) / 'System32/Taskmgr.exe'))
        elif action == 'launch_terminal':
            os.startfile(r'shell:AppsFolder\Microsoft.WindowsTerminal_8wekyb3d8bbwe!App')
        elif action in ('media_play', 'media_next', 'media_prev', 'media_seek'):
            asyncio.run(control_media(action, payload.get('position') if isinstance(payload, dict) else None))
        elif action == 'discord_voice_settings':
            os.startfile('discord://-/settings/voice')
        elif action in ('discord_mute', 'discord_deafen', 'discord_screen'):
            pyautogui.press({'discord_mute': 'f15', 'discord_deafen': 'f16', 'discord_screen': 'f17'}[action])
            return {'ok': True, 'message': 'Key sent. Discord needs the matching F15/F16/F17 keybind.'}
        elif action in ('discord_ptt_down', 'discord_ptt_up', 'discord_ptt_hold'):
            with ptt_lock:
                if action.endswith('_down'):
                    if not held_ptt:
                        pyautogui.keyDown('f18')
                    held_ptt.add(request.sid)
                    ptt_expiry[request.sid] = time.monotonic() + 5
                elif action == 'discord_ptt_hold':
                    if request.sid in held_ptt:
                        ptt_expiry[request.sid] = time.monotonic() + 5
                else:
                    held_ptt.discard(request.sid)
                    ptt_expiry.pop(request.sid, None)
                    if not held_ptt:
                        pyautogui.keyUp('f18')
        else:
            raise ValueError('Unknown command.')
        return {'ok': True}
    except Exception as exc:
        app.logger.warning('Command failed: %s', exc)
        return {'ok': False, 'message': str(exc)}


@socketio.on('disconnect')
def release_ptt():
    with power_lock:
        power_pending.pop(request.sid, None)
    with ptt_lock:
        if request.sid in held_ptt:
            held_ptt.discard(request.sid)
            ptt_expiry.pop(request.sid, None)
            if not held_ptt:
                pyautogui.keyUp('f18')


@app.route('/api/steam/games')
def steam_games():
    if not paired():
        return jsonify(ok=False, message='Pair this device first.'), 401
    root = steam_root()
    games = installed_games(root)
    for game in games:
        game['art'] = f"/api/steam/art/{game['appid']}" if root and cover_art(str(root), game['appid']) else '/static/icons/steam.png'
    return jsonify(games=games, installed=root is not None)


@app.route('/api/steam/art/<int:appid>')
def steam_art(appid):
    if not paired():
        abort(401)
    root = steam_root()
    if not root or str(appid) not in {game['appid'] for game in installed_games(root)}:
        abort(404)
    art = cover_art(str(root), str(appid))
    if not art:
        abort(404)
    return send_file(art[0], mimetype=art[1])


@app.route('/')
def index():
    return render_template('index.html' if paired() else 'pair.html', weather_city=os.environ.get('DECK_CITY', 'Hanoi'))


if __name__ == '__main__':
    socketio.start_background_task(background_data_fetch)
    socketio.start_background_task(weather_loop)
    socketio.start_background_task(audio_loop)
    socketio.start_background_task(ptt_watchdog)
    socketio.run(app, host='0.0.0.0', port=5000, allow_unsafe_werkzeug=True)
