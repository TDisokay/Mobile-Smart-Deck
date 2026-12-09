"""Persistent local pairing credentials; never sent to remote clients."""
import json
import os
from pathlib import Path
import secrets
from werkzeug.security import generate_password_hash

STATE_PATH = Path(__file__).with_name('.deck-access.json')


def load_credentials():
    if not STATE_PATH.exists():
        pin = f'{secrets.randbelow(1_000_000):06d}'
        value = {'secret': secrets.token_hex(32), 'pin': pin,
                 'pin_hash': generate_password_hash(pin)}
        # Exclusive creation avoids overwriting a running server's credentials.
        try:
            with STATE_PATH.open('x', encoding='utf-8') as output:
                json.dump(value, output)
            os.chmod(STATE_PATH, 0o600)
        except FileExistsError:
            pass
    return json.loads(STATE_PATH.read_text(encoding='utf-8'))


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Show the local deck pairing PIN or reset all paired devices.')
    parser.add_argument('--reset', action='store_true')
    args = parser.parse_args()
    if args.reset:
        STATE_PATH.unlink(missing_ok=True)
    credentials = load_credentials()
    print('Pairing PIN:', credentials['pin'])
    if args.reset:
        print('Restart the deck to apply the new PIN and revoke existing sessions.')
