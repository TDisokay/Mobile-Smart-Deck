# Contributing

Use Windows and Python 3.12. Follow README.md to install dependencies, then run `python -m unittest discover -s tests -v` using the virtual environment.

Keep changes focused and preserve iPadOS 15 compatibility. Exercise changed UI controls in a browser. Mock subprocesses, key presses, audio changes, and power actions in tests; never invoke destructive power commands from tests.

Never commit `.deck-access.json`, `config.local.json`, logs, `.env` files, virtual environments, or weather caches. Before publishing, review both tracked and untracked files with `git status --short`, review the diff, and confirm the target with `git remote -v`. Run a secret scanner against the proposed changes and history before a public release.

Keep the upstream copyright and license. Include source and license information when adding third-party assets. App icons identify their associated applications and do not imply endorsement.
