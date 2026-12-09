import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import app


class ControlsTest(unittest.TestCase):
    def setUp(self):
        self.http = app.app.test_client()
        with self.http.session_transaction() as session:
            session['paired'] = True
        self.client = app.socketio.test_client(app.app, flask_test_client=self.http)

    def tearDown(self):
        self.client.disconnect()

    def command(self, payload):
        return self.client.emit('button_pressed', payload, callback=True)

    def test_firefox_launcher_uses_detected_executable(self):
        with patch('app.find_firefox', return_value=r'C:\Firefox\firefox.exe'), patch('app.subprocess.Popen') as launch:
            self.assertTrue(self.command({'action': 'launch_firefox'})['ok'])
            launch.assert_called_once_with([r'C:\Firefox\firefox.exe'])

    def test_missing_browser_and_unknown_commands_report_errors(self):
        with patch('app.find_firefox', return_value=None):
            self.assertFalse(self.command({'action': 'launch_firefox'})['ok'])
        for payload in (None, {}, 'unknown', {'action': 'discord_invalid'}):
            self.assertFalse(self.command(payload)['ok'])

    def test_limusic_launcher(self):
        with patch('app.Path.is_file', return_value=True), patch('app.subprocess.Popen') as launch:
            self.assertTrue(self.command({'action': 'launch_limusic'})['ok'])
            self.assertTrue(launch.call_args.args[0][0].endswith('limusic-app.exe'))

    def test_media_without_session_reports_actionable_error(self):
        with patch('app.media_session', new=AsyncMock(return_value=None)):
            result = self.command({'action': 'media_play'})
            self.assertFalse(result['ok'])
            self.assertIn('Start music', result['message'])

    def test_seek_clamps_to_track_duration_and_converts_to_ticks(self):
        session = SimpleNamespace(get_timeline_properties=lambda: SimpleNamespace(
            start_time=SimpleNamespace(total_seconds=lambda: 0), end_time=SimpleNamespace(total_seconds=lambda: 120)),
            try_change_playback_position_async=AsyncMock(return_value=True))
        with patch('app.media_session', new=AsyncMock(return_value=session)):
            self.assertTrue(self.command({'action': 'media_seek', 'position': 999})['ok'])
            session.try_change_playback_position_async.assert_awaited_once_with(1_200_000_000)
            self.assertFalse(self.command({'action': 'media_seek', 'position': 'nan'})['ok'])

    def test_ptt_releases_on_disconnect_and_preserves_other_clients(self):
        other = app.socketio.test_client(app.app, flask_test_client=self.http)
        with patch('app.pyautogui.keyDown') as down, patch('app.pyautogui.keyUp') as up:
            self.command('discord_ptt_down')
            other.emit('button_pressed', 'discord_ptt_down', callback=True)
            down.assert_called_once_with('f18')
            self.client.disconnect()
            up.assert_not_called()
            other.disconnect()
            up.assert_called_once_with('f18')
        self.client = app.socketio.test_client(app.app, flask_test_client=self.http)

    def test_media_command_rejected_by_player_reports_failure(self):
        session = SimpleNamespace(try_toggle_play_pause_async=AsyncMock(return_value=False),
            try_skip_next_async=AsyncMock(), try_skip_previous_async=AsyncMock())
        with patch('app.media_session', new=AsyncMock(return_value=session)):
            self.assertFalse(self.command('media_play')['ok'])

    def test_ptt_lease_releases_a_lost_client(self):
        app.held_ptt.add('lost-client')
        app.ptt_expiry['lost-client'] = 0
        with patch('app.pyautogui.keyUp') as release, patch('app.socketio.sleep', side_effect=RuntimeError('stop loop')):
            with self.assertRaises(RuntimeError):
                app.ptt_watchdog()
            release.assert_called_once_with('f18')
        self.assertNotIn('lost-client', app.held_ptt)

    def test_page_and_local_assets(self):
        http = self.http
        page = http.get('/')
        self.assertEqual(page.status_code, 200)
        self.assertIn(b'launch_firefox', page.data)
        self.assertNotIn(b'launch_brave', page.data)
        for asset in ('style.css', 'deck.js', 'socket.io.min.js'):
            with http.get('/static/' + asset) as response:
                self.assertEqual(response.status_code, 200)


if __name__ == '__main__':
    unittest.main()
