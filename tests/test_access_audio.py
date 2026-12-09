import unittest
from unittest.mock import patch, MagicMock
import math
import app
import deck_audio


class AccessTest(unittest.TestCase):
    def setUp(self):
        self.http = app.app.test_client()
        app.pair_attempts.clear()

    def tearDown(self):
        app.pair_attempts.clear()

    def pair(self, pin=None, **kwargs):
        return self.http.post('/api/pair', json={'pin': pin or app.credentials['pin']},
            headers={'X-Deck-Request':'1'}, **kwargs)

    def test_unpaired_page_and_socket_rejected(self):
        response = self.http.get('/')
        self.assertIn(b'Pair your device', response.data)
        self.assertNotIn(b'launch_firefox', response.data)
        self.assertNotIn(app.credentials['pin'].encode(), response.data)
        socket = app.socketio.test_client(app.app, flask_test_client=self.http)
        self.assertFalse(socket.is_connected())

    def test_pairing_persists_and_allows_socket(self):
        response = self.pair()
        self.assertEqual(response.status_code, 200)
        self.assertIn('HttpOnly', response.headers['Set-Cookie'])
        self.assertIn('SameSite=Strict', response.headers['Set-Cookie'])
        self.assertTrue(self.http.get('/api/session').json['paired'])
        socket = app.socketio.test_client(app.app, flask_test_client=self.http)
        self.assertTrue(socket.is_connected())
        socket.disconnect()

    def test_pin_only_visible_from_loopback_and_never_cached(self):
        local = self.http.get('/pairing-code')
        self.assertEqual(local.status_code, 200)
        self.assertEqual(local.headers['Cache-Control'], 'no-store')
        remote = self.http.get('/pairing-code', environ_base={'REMOTE_ADDR':'192.168.1.40'})
        self.assertEqual(remote.status_code, 403)

    def test_wrong_pin_and_rate_limit(self):
        wrong = '000000' if app.credentials['pin'] != '000000' else '111111'
        for _ in range(5):
            self.assertEqual(self.pair(wrong).status_code, 401)
        self.assertEqual(self.pair().status_code, 429)
        self.assertFalse(self.http.get('/api/session').json['paired'])

    def test_cross_origin_and_missing_header_pairing_rejected(self):
        self.assertEqual(self.http.post('/api/pair', json={'pin':app.credentials['pin']}).status_code,403)
        self.assertEqual(self.http.post('/api/pair', json={'pin':app.credentials['pin']},
            headers={'X-Deck-Request':'1','Origin':'https://example.com'}).status_code,403)

    def test_expired_cookie_cannot_connect(self):
        self.pair()
        with patch.dict(app.app.config, SECRET_KEY='different-server-secret'):
            self.assertFalse(app.socketio.test_client(app.app, flask_test_client=self.http).is_connected())


class AudioTest(unittest.TestCase):
    def setUp(self):
        self.device = MagicMock()
        self.device.id='speakers'
        self.device.EndpointVolume.GetMasterVolumeLevelScalar.return_value=.4
        self.device.EndpointVolume.GetMute.return_value=0
        self.patches = [patch('deck_audio.comtypes.CoInitialize'), patch('deck_audio.comtypes.CoUninitialize'),
            patch('deck_audio.AudioUtilities.GetSpeakers',return_value=self.device),
            patch('deck_audio.AudioUtilities.GetAllDevices',return_value=[self.device])]
        for item in self.patches: item.start()

    def tearDown(self):
        for item in reversed(self.patches): item.stop()

    def test_volume_and_mute(self):
        self.device.FriendlyName='Speakers'
        deck_audio.control_audio('audio_volume',{'volume':35})
        self.device.EndpointVolume.SetMasterVolumeLevelScalar.assert_called_once_with(.35,None)
        deck_audio.control_audio('audio_mute',{'muted':True})
        self.device.EndpointVolume.SetMute.assert_called_once_with(1,None)

    def test_invalid_audio_values_do_not_change_volume(self):
        for value in (-1,101,'nan',float('inf')):
            with self.assertRaises(ValueError):
                deck_audio.control_audio('audio_volume',{'volume':value})
        self.device.EndpointVolume.SetMasterVolumeLevelScalar.assert_not_called()
        with self.assertRaises(ValueError): deck_audio.control_audio('audio_mute',{'muted':'yes'})

    def test_output_selection_validates_connected_devices(self):
        self.device.FriendlyName='Speakers'
        with patch('deck_audio.AudioUtilities.SetDefaultDevice') as change:
            with self.assertRaises(ValueError): deck_audio.control_audio('audio_output',{'device':'gone'})
            change.assert_not_called()
            deck_audio.control_audio('audio_output',{'device':'speakers'})
            self.assertEqual(change.call_args.args[0],'speakers')


if __name__=='__main__': unittest.main()
