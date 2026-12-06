---
description: Open the liquid-glass calendar and memo pages locally
---

Run `python mcp_server.py --serve` from the plugin checkout location (use the
actual path where the plugin was installed).

This starts a local server on 127.0.0.1:8765 and opens the calendar page in the
default browser. It keeps serving `calendar.json`, `memos.json`,
`reminders.json` and `topics.json` from `~/.calendar-plugin/` so both pages
always show fresh data.

- Calendar: http://127.0.0.1:8765/
- Memo: http://127.0.0.1:8765/memo.html

Due reminders pop up on the calendar page. For a desktop notification and a
sound without a browser tab, run `python mcp_server.py --watch`.

If the port is taken, use `python mcp_server.py --serve --port=8900`.
