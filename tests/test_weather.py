from datetime import datetime, timezone
import unittest
from unittest.mock import Mock
import requests
from deck_weather import WeatherClient, MAX_AGE

NOW = 1800000000

def response(source='met', temperature=28):
    stamp = datetime.fromtimestamp(NOW, timezone.utc).isoformat()
    body = {'properties': {'timeseries': [{'time': stamp, 'data': {'instant': {'details': {'air_temperature': temperature}}}}]}} if source == 'met' else {'current_weather': {'time': stamp, 'temperature': temperature}}
    result = Mock(status_code=200, headers={})
    result.json.return_value = body
    return result

class WeatherTests(unittest.TestCase):
    def setUp(self):
        self.session = Mock()
        self.client = WeatherClient(session=self.session, latitude=10, longitude=20)

    def test_primary_and_cache(self):
        self.session.get.return_value = response()
        self.assertEqual(self.client.refresh(NOW)['source'], 'MET Norway')
        self.assertFalse(self.client.refresh(NOW + 60)['stale'])
        self.assertEqual(self.session.get.call_count, 1)

    def test_fallback_after_timeout(self):
        self.session.get.side_effect = [requests.Timeout(), response('fallback')]
        self.assertEqual(self.client.refresh(NOW)['source'], 'Open-Meteo')

    def test_both_fail_preserves_then_expires(self):
        self.session.get.return_value = response()
        self.client.refresh(NOW)
        self.session.get.side_effect = requests.Timeout()
        state = self.client.refresh(NOW + 700)
        self.assertEqual(state['temp'], 28)
        self.assertTrue(state['stale'])
        self.assertIsNone(self.client.refresh(NOW + MAX_AGE + 1)['temp'])

    def test_invalid_primary_falls_back(self):
        self.session.get.side_effect = [response(temperature=float('nan')), response('fallback', 29)]
        self.assertEqual(self.client.refresh(NOW)['temp'], 29)

    def test_conditional_request(self):
        first = response()
        first.headers = {'Last-Modified': 'Tue, 15 Jan 2027 08:00:00 GMT'}
        unchanged = Mock(status_code=304, headers={})
        self.session.get.side_effect = [first, unchanged]
        self.client.refresh(NOW)
        state = self.client.refresh(NOW + 700)
        self.assertEqual(state['updated_at'], NOW + 700)
        self.assertIn('If-Modified-Since', self.session.get.call_args.kwargs['headers'])
        self.assertEqual(self.client.refresh(NOW + 710)['updated_at'], NOW + 700)

    def test_old_forecast_rejected(self):
        self.session.get.side_effect = [response(), response('fallback')]
        self.assertIsNone(self.client.refresh(NOW + 8000)['temp'])

if __name__ == '__main__':
    unittest.main()
