import unittest
from unittest.mock import patch
import app
import deck_power


class TabsCommandsTest(unittest.TestCase):
    def setUp(self):
        self.http=app.app.test_client()
        with self.http.session_transaction() as session: session['paired']=True
        self.client=app.socketio.test_client(app.app,flask_test_client=self.http)

    def tearDown(self):
        if self.client.is_connected(): self.client.disconnect()

    def command(self,action,**values):
        return self.client.emit('button_pressed',{'action':action,**values},callback=True)

    def test_voicemod_launch_uses_detected_path(self):
        with patch('app.find_voicemod',return_value=r'C:\Voicemod\Voicemod.exe'),patch('app.subprocess.Popen') as launch:
            self.assertTrue(self.command('launch_voicemod')['ok'])
            launch.assert_called_once_with([r'C:\Voicemod\Voicemod.exe'])

    def test_power_requires_confirmation_and_token_is_single_use(self):
        with patch('app.socketio.start_background_task') as task:
            self.assertFalse(self.command('power_execute',token='fake')['ok'])
            result=self.command('power_prepare',operation='shutdown')
            self.assertTrue(result['ok'])
            task.assert_not_called()
            self.assertTrue(self.command('power_execute',token=result['token'])['ok'])
            task.assert_called_once()
            self.assertEqual(task.call_args.args[1],'shutdown')
            self.assertFalse(self.command('power_execute',token=result['token'])['ok'])

    def test_cancel_expiry_and_invalid_power_action(self):
        with patch('app.socketio.start_background_task') as task:
            self.assertFalse(self.command('power_prepare',operation='arbitrary')['ok'])
            result=self.command('power_prepare',operation='sleep')
            self.command('power_cancel')
            self.assertFalse(self.command('power_execute',token=result['token'])['ok'])
            result=self.command('power_prepare',operation='restart')
            for sid,pending in list(app.power_pending.items()):
                app.power_pending[sid]=(pending[0],pending[1],0)
            self.assertFalse(self.command('power_execute',token=result['token'])['ok'])
            task.assert_not_called()

    def test_confirmation_bound_to_socket_and_removed_on_disconnect(self):
        other=app.socketio.test_client(app.app,flask_test_client=self.http)
        try:
            result=self.command('power_prepare',operation='lock')
            with patch('app.socketio.start_background_task') as task:
                denied=other.emit('button_pressed',{'action':'power_execute','token':result['token']},callback=True)
                self.assertFalse(denied['ok']);task.assert_not_called()
            self.client.disconnect()
            self.assertFalse(app.power_pending)
        finally: other.disconnect()

    def test_windows_power_commands_are_not_forced(self):
        with patch('deck_power.subprocess.run') as run:
            deck_power.execute_power('shutdown')
            self.assertEqual(run.call_args.args[0][1:],['/s','/t','0'])
            deck_power.execute_power('restart')
            self.assertEqual(run.call_args.args[0][1:],['/r','/t','0'])

    def test_sleep_uses_suspend_api_without_hibernation(self):
        from contextlib import nullcontext
        with patch('deck_power.shutdown_privilege', return_value=nullcontext()), patch('deck_power.ctypes.WinDLL') as library:
            library.return_value.SetSuspendState.return_value = 1
            deck_power.execute_power('sleep')
            library.return_value.SetSuspendState.assert_called_once_with(False, False, False)

    def test_tabs_and_app_launcher_separation(self):
        response=self.http.get('/')
        for page in ('apps','steam','power'):
            self.assertIn(f'id="{page}"'.encode(),response.data)
        self.assertIn(b'power-confirmation',response.data)
        self.assertIn(b'launch_voicemod',response.data)
        self.assertNotIn(b'id="voicemod"',response.data)


if __name__=='__main__': unittest.main()
