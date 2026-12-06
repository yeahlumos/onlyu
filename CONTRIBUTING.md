# Contributing

Use Windows and Python 3.12. Create a virtual environment and install `requirements-build.txt`. Before opening a pull request, run:

```powershell
python -m unittest discover -s tests
python tools/check_runtime.py
```

These checks use test data and disposable windows, not real WeChat messages. Database verification using `python app.py --diagnose` requires a logged-in local WeChat account and is not run in CI.

Keep message reading local and read only. Do not add message sending, DLL injection, hooks, process memory writes, OCR or hidden-window rendering dependencies to the notification path. Preserve the tray UI, explicit alert acknowledgement and default paused startup.

Do not attach personal `config.json`, database files, keys, message logs or account identifiers to issues or pull requests. For compatibility reports, include the WeChat version, Windows version and a redacted error message.

Contributions to code are accepted under GPL-3.0-only. Third-party artwork requires its own source and permission information.
