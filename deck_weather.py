"""Cached local weather with MET Norway primary and Open-Meteo fallback."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
import logging
import math
import os
from pathlib import Path
import time
import requests

SOURCES = {'MET Norway': 'https://www.met.no/en', 'Open-Meteo': 'https://open-meteo.com/'}
MAX_AGE = 6 * 3600


class WeatherClient:
    def __init__(self, cache_path=None, session=None, latitude=None, longitude=None):
        lat = latitude if latitude is not None else os.environ.get('DECK_LATITUDE')
        lon = longitude if longitude is not None else os.environ.get('DECK_LONGITUDE')
        self.enabled = lat not in (None, '') and lon not in (None, '')
        self.latitude = round(float(lat), 4) if self.enabled else None
        self.longitude = round(float(lon), 4) if self.enabled else None
        self.cache_path = Path(cache_path) if cache_path else None
        self.session = session or requests.Session()
        self.sample = None
        self.met_sample = None
        self.met_modified = None
        self.met_after = 0
        self.met_failed = False
        self.log = logging.getLogger(__name__)
        if self.cache_path:
            try:
                saved = json.loads(self.cache_path.read_text(encoding='utf-8'))
                if saved['coordinates'] == [self.latitude, self.longitude]:
                    sample = saved['sample']
                    if sample['source'] in SOURCES and self.valid_temperature(sample['temp']) and 0 <= time.time() - sample['updated_at'] <= MAX_AGE:
                        self.sample = sample
            except (OSError, ValueError, KeyError, TypeError):
                pass

    @staticmethod
    def valid_temperature(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and -90 <= value <= 65

    def snapshot(self, stale=False, now=None):
        now = time.time() if now is None else now
        if not self.sample or not 0 <= now - self.sample['updated_at'] <= MAX_AGE:
            return {'temp': None, 'source': None, 'stale': False, 'updated_at': None}
        return dict(self.sample, stale=stale or now - self.sample['updated_at'] > 3600,
                    source_url=SOURCES[self.sample['source']])

    def _save(self, sample):
        self.sample = sample
        if self.cache_path:
            try:
                temporary = self.cache_path.with_suffix('.tmp')
                temporary.write_text(json.dumps({'coordinates': [self.latitude, self.longitude], 'sample': sample}), encoding='utf-8')
                temporary.replace(self.cache_path)
            except OSError:
                self.log.warning('Could not save weather cache')

    def _met(self, now):
        headers = {'User-Agent': os.environ.get('DECK_WEATHER_USER_AGENT', 'MobileSmartDeck/1.0 (personal local weather display)')}
        if self.met_modified and self.met_sample:
            headers['If-Modified-Since'] = self.met_modified
        response = self.session.get('https://api.met.no/weatherapi/locationforecast/2.0/compact',
            params={'lat': f'{self.latitude:.4f}', 'lon': f'{self.longitude:.4f}'}, headers=headers, timeout=(5, 15))
        response.raise_for_status()
        expiry = now + 600
        try:
            expiry = max(expiry, parsedate_to_datetime(response.headers['Expires']).timestamp())
        except (KeyError, TypeError, ValueError, OverflowError):
            pass
        self.met_after = expiry
        if response.status_code == 304 and self.met_sample:
            if abs(self.met_sample['valid_at'] - now) > 7200:
                raise ValueError('MET Norway returned an outdated forecast')
            self.met_sample = dict(self.met_sample, updated_at=now)
            return self.met_sample
        series = response.json()['properties']['timeseries']
        def timestamp(point):
            return datetime.fromisoformat(point['time'].replace('Z', '+00:00')).timestamp()
        point = min(series, key=lambda item: abs(timestamp(item) - now))
        observed = timestamp(point)
        if abs(observed - now) > 7200:
            raise ValueError('MET Norway returned an outdated forecast')
        value = point['data']['instant']['details']['air_temperature']
        if not self.valid_temperature(value):
            raise ValueError('Invalid MET Norway temperature')
        sample = {'temp': round(value, 1), 'source': 'MET Norway', 'updated_at': now, 'valid_at': observed}
        self.met_sample = sample
        self.met_modified = response.headers.get('Last-Modified')
        return sample

    def _fallback(self, now):
        response = self.session.get('https://api.open-meteo.com/v1/forecast', params={
            'latitude': self.latitude, 'longitude': self.longitude, 'current_weather': 'true'}, timeout=(5, 15))
        response.raise_for_status()
        current = response.json()['current_weather']
        value = current['temperature']
        if not self.valid_temperature(value):
            raise ValueError('Invalid Open-Meteo temperature')
        valid_at = datetime.fromisoformat(current['time'].replace('Z', '+00:00'))
        if valid_at.tzinfo is None:
            valid_at = valid_at.replace(tzinfo=timezone.utc)
        if abs(valid_at.timestamp() - now) > 7200:
            raise ValueError('Open-Meteo returned outdated weather')
        return {'temp': round(value, 1), 'source': 'Open-Meteo', 'updated_at': now, 'valid_at': valid_at.timestamp()}

    def refresh(self, now=None):
        now = time.time() if now is None else now
        if not self.met_failed and now < self.met_after and self.met_sample and abs(self.met_sample['valid_at'] - now) <= 7200:
            self.sample = self.met_sample
            return self.snapshot(now=now)
        if now >= self.met_after:
            try:
                self._save(self._met(now))
                self.met_failed = False
                return self.snapshot(now=now)
            except (requests.RequestException, ValueError, KeyError, IndexError, TypeError, OverflowError) as exc:
                self.log.warning('MET Norway weather failed: %s', exc)
                self.met_failed = True
                self.met_after = max(self.met_after, now + 60)
        try:
            self._save(self._fallback(now))
            return self.snapshot(now=now)
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError, OverflowError) as exc:
            self.log.warning('Fallback weather failed: %s', exc)
            return self.snapshot(stale=True, now=now)
