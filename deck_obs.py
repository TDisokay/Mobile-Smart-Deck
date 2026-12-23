"""Local OBS recording controls for paired deck clients."""
import os
from threading import Lock

import obsws_python

ACTIONS = {
    'obs_start': 'start_record',
    'obs_pause': 'pause_record',
    'obs_resume': 'resume_record',
    'obs_stop': 'stop_record',
}
LOCK = Lock()


def control_obs(action, scene=None):
    password = os.environ.get('DECK_OBS_PASSWORD')
    if not password:
        raise ValueError('Set the OBS WebSocket password in Smart Deck config.')
    try:
        with LOCK:
            client = obsws_python.ReqClient(
                host='127.0.0.1', port=int(os.environ.get('DECK_OBS_PORT', '4455')),
                password=password, timeout=1,
            )
            try:
                if action in ACTIONS:
                    getattr(client, ACTIONS[action])()
                elif action == 'obs_scene':
                    if not isinstance(scene, str) or not 0 < len(scene) <= 256:
                        raise ValueError('Choose an OBS scene.')
                    client.set_current_program_scene(scene)
                status = client.get_record_status()
                scenes = client.get_scene_list()
                return {
                    'active': status.output_active,
                    'paused': status.output_paused,
                    'time': status.output_timecode,
                    'scene': scenes.current_program_scene_name,
                    'scenes': [item['sceneName'] for item in scenes.scenes],
                }
            finally:
                client.disconnect()
    except Exception:
        raise ValueError('OBS could not complete the request. Check that OBS is open and its WebSocket settings match.') from None
