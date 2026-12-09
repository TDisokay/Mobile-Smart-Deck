"""Windows Core Audio access. COM objects stay on the calling thread."""
import math
import threading
import comtypes
from pycaw.pycaw import AudioUtilities
from pycaw.constants import ERole

_audio_lock = threading.Lock()


def audio_state():
    with _audio_lock:
        comtypes.CoInitialize()
        try:
            device = AudioUtilities.GetSpeakers()
            if device is None:
                raise ValueError('No active audio output.')
            endpoint = device.EndpointVolume
            return {'available': True, 'volume': round(endpoint.GetMasterVolumeLevelScalar() * 100),
                    'muted': bool(endpoint.GetMute()), 'output': device.id,
                    'devices': [{'id': item.id, 'name': item.FriendlyName or 'Audio output'}
                                for item in AudioUtilities.GetAllDevices(data_flow=0, device_state=1)]}
        finally:
            comtypes.CoUninitialize()


def control_audio(action, payload):
    with _audio_lock:
        comtypes.CoInitialize()
        try:
            device = AudioUtilities.GetSpeakers()
            if device is None:
                raise ValueError('No active audio output.')
            endpoint = device.EndpointVolume
            if action == 'audio_volume':
                value = float(payload.get('volume', float('nan')))
                if not math.isfinite(value) or not 0 <= value <= 100:
                    raise ValueError('Volume must be between 0 and 100.')
                endpoint.SetMasterVolumeLevelScalar(value / 100, None)
            elif action == 'audio_mute':
                if not isinstance(payload.get('muted'), bool):
                    raise ValueError('Invalid mute value.')
                endpoint.SetMute(int(payload['muted']), None)
            elif action == 'audio_output':
                device_id = payload.get('device')
                if device_id not in {item.id for item in AudioUtilities.GetAllDevices(data_flow=0, device_state=1)}:
                    raise ValueError('That audio output is no longer connected.')
                AudioUtilities.SetDefaultDevice(device_id, roles=[ERole.eConsole, ERole.eMultimedia])
            else:
                raise ValueError('Unknown audio command.')
        finally:
            comtypes.CoUninitialize()
    return audio_state()
