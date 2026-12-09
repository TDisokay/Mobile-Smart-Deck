import json
from pathlib import Path
import shutil
import struct
import unittest
from unittest.mock import patch
import uuid
import app
import deck_steam


class SteamLibraryTest(unittest.TestCase):
    def setUp(self):
        self.temp_root = (Path('.tmp') / ('steam-test-' + uuid.uuid4().hex)).resolve()
        self.temp_root.mkdir(parents=True)
        self.steam = self.temp_root / 'Steam'
        self.other = self.temp_root / 'Other Library'
        for root in (self.steam, self.other): (root / 'steamapps/common').mkdir(parents=True)
        other = str(self.other).replace('\\','\\\\')
        (self.steam/'steamapps/libraryfolders.vdf').write_text('"libraryfolders" { "0" { "path" "'+str(self.steam).replace('\\','\\\\')+'" "label" "" } "1" { "path" "'+other+'" "label" "" } }',encoding='utf-8')
        self.http=app.app.test_client()
        with self.http.session_transaction() as session: session['paired']=True
        self.client=app.socketio.test_client(app.app,flask_test_client=self.http)

    def tearDown(self):
        self.client.disconnect()
        self.assertTrue(self.temp_root.is_relative_to(Path('.tmp').resolve()))
        shutil.rmtree(self.temp_root)

    def manifest(self,root,appid,name,folder='Test',state='4',make_dir=True):
        if make_dir: (root/'steamapps/common'/folder).mkdir(exist_ok=True)
        (root/f'steamapps/appmanifest_{appid}.acf').write_text(f'"AppState" {{ "appid" "{appid}" "name" "{name}" "installdir" "{folder}" "StateFlags" "{state}" }}',encoding='utf-8')

    def test_multiple_libraries_empty_values_and_sorted_names(self):
        self.manifest(self.steam,'100','Zoo');self.manifest(self.other,'200','Alpha')
        self.assertEqual([g['name'] for g in deck_steam.installed_games(self.steam)],['Alpha','Zoo'])

    def test_filter_uninstalled_bonus_and_redistributables_and_bad_manifests(self):
        self.manifest(self.steam,'100','Keep')
        self.manifest(self.steam,'101','Missing',folder='Missing',make_dir=False)
        self.manifest(self.steam,'102','Downloading',state='2')
        self.manifest(self.steam,'103','Game Bonus Content')
        self.manifest(self.steam,'228980','Steamworks Common Redistributables')
        (self.steam/'steamapps/appmanifest_bad.acf').write_text('"AppState" { "broken"',encoding='utf-8')
        self.assertEqual([g['appid'] for g in deck_steam.installed_games(self.steam)],['100'])

    def test_cover_supports_new_hashed_cache_folders(self):
        folder=self.steam/'appcache/librarycache/100/hash';folder.mkdir(parents=True)
        art=folder/'library_capsule.png'
        art.write_bytes(b'\x89PNG\r\n\x1a\n'+b'\x00'*8+struct.pack('>II',600,900))
        self.assertEqual(deck_steam.cover_art(str(self.steam),'100'),(str(art),'image/png'))

    def test_library_api_is_protected(self):
        anonymous=app.app.test_client()
        self.assertEqual(anonymous.get('/api/steam/games').status_code,401)
        self.assertEqual(anonymous.get('/api/steam/art/100').status_code,401)
        self.manifest(self.steam,'100','Test Game')
        with patch('app.steam_root',return_value=self.steam):
            response=self.http.get('/api/steam/games')
            self.assertEqual(response.json['games'][0]['name'],'Test Game')
            self.assertEqual(response.json['games'][0]['art'],'/static/icons/steam.png')

    def test_launch_validates_against_installed_library_and_exact_uri(self):
        with patch('app.installed_games',return_value=[{'appid':'100','name':'Test Game'}]),patch('app.os.startfile') as launch:
            for invalid in ('999','100/extra','-1',100,'100;cmd'):
                result=self.client.emit('button_pressed',{'action':'steam_launch','appid':invalid},callback=True)
                self.assertFalse(result['ok'])
            launch.assert_not_called()
            result=self.client.emit('button_pressed',{'action':'steam_launch','appid':'100'},callback=True)
            self.assertTrue(result['ok']);launch.assert_called_once_with('steam://rungameid/100')


if __name__=='__main__': unittest.main()
