---
description: Open the memo workspace page locally
---

Run `python mcp_server.py --serve` from the plugin checkout location (use the
actual path where the plugin was installed), then open:

http://127.0.0.1:8765/memo.html

The memo page has jelly note cards, pin / done / pause, a full editor with
timed and repeating reminders, and a Link topics view that draws a line from a
note to a topic in the right-hand directory.

To get desktop notifications when a memo is due without keeping a browser tab
open, run `python mcp_server.py --watch` in a separate terminal.
