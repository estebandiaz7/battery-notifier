# macOS battery notifier

No extra install is needed on macOS as long as `python3` is available.
This tool uses built-in macOS commands (`pmset`, `osascript`) and Python standard library only.

Quick check:

```bash
python3 --version
```

If that command works, you can run the script directly. If not, install Python 3 first.

From the `battery-notifier` folder, use:

Check for battery level on console

```bash
python3 battery_notifier.py
```

Check every 15 minutes and notify if battery is at or below 21% (plug in) or at or above 85% while charging (disconnect)

```bash
python3 battery_notifier.py --watch --interval 900
```

To do a quick test use:

```bash
python3 battery_notifier.py --threshold 99
```

### Important thing to remember

Discharging notification threshold is 21% (you can override with `--threshold`).

Charging high threshold defaults to 85% (you can override with `--full-threshold`).

## RAM and CPU Usage

Measured on a Mac (values can vary by machine and Python version):

- Max RAM used: ~14.6 MB
- CPU time per check: ~0.03s (0.02s user + 0.01s sys)
- Wall time per check: ~0.04s
- RAM while running (`--watch`): ~10–20 MB
- Average CPU over time: near zero
- Every 15 min (`900s`): ~0.003% of one core
- Every 30 min (`1800s`): ~0.002% of one core

This tool is very lightweight.

## Troubleshooting notifications

1. Confirm the command actually succeeded:

```bash
osascript -e 'display notification "Test" with title "Terminal"'
echo $?
```

If `echo $?` is `0`, AppleScript ran without error.

2. Look under the right app name in Settings:

- Open **System Settings -> Notifications**.
- Enable notifications for the app that runs your shell (for example: **Terminal**, **Cursor**, **iTerm**, **Warp**, or **VS Code**).
- For integrated terminals, use the host app name (for example **Cursor**), not `Terminal`.

3. Force Script Editor to register once:

- Open **Script Editor** and run:

```applescript
display notification "Test" with title "Script Editor"
```

- Allow notifications if prompted, then check Notifications settings again.

4. See if anything is only in Notification Center:

- Click the date/time in the menu bar to open **Notification Center**.
- Sometimes notifications are delivered there without a pop-up banner.

5. Rule out Focus:

- Turn off **Focus** / **Do Not Disturb**.
- Active Focus modes can hide banners even when commands succeed.

## License

MIT License. Copyright (c) 2026 Esteban Díaz. See [LICENSE](LICENSE).
