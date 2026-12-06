# calendar — a calm calendar for ADHD brains 📅

Local-first calendar + memo + reminder tools for Claude Code, plus two quiet pages:

- a **liquid-glass calendar** with real iOS 26-style refraction (Snell's law →
  `feDisplacementMap`), hand-drawn divider lines, and a soft today-glow;
- a **memo workspace** with frosted note cards, pin / done / pause, timed and
  repeating reminders, and a **Link topics** view that draws a line between a
  note and its topic.

No cloud. No account. Your data lives in JSON files on your machine.

![Memo workspace](screenshot-memo.jpg)

## What's inside

| Piece | What it does |
|-------|--------------|
| `mcp_server.py` | MCP tools (`calendar` / `memo` / `reminder`), pure Python stdlib |
| `glass-calendar.html` | The pretty calendar page, opens in any Chromium browser |
| `memo.html` | The memo workspace: cards, editor, Link topics |
| `memo-workspace.js` / `memo-workspace.css` | Memo layout, jelly cards and the animated link line |
| `background.jpg` | The default memo page background (replace it with your own) |
| `python mcp_server.py --serve` | Serves both pages + your data locally |
| `python mcp_server.py --watch` | Desktop alarm: quotes due memos and reminders out loud |
| `skills/liquid-glass/SKILL.md` | Teaches Claude how to recreate the glass effect in any project |

## Install (as a Claude Code plugin)

```bash
claude plugin install jiwanjia/calendar
# or, on Claude Code 2.1.275+:
# /plugin install calendar --marketplace jiwanjia/calendar
```

Or clone the repo and ask Claude to add it:

```bash
git clone https://github.com/jiwanjia/calendar.git
cd calendar
claude mcp add calendar -- python mcp_server.py
```

## Use

Just talk to Claude:

```
calendar add 8月20日 14:30 看牙医 category=health
calendar list
calendar month 2026-08

memo add 买牛奶 — 下班路上买
memo add 周五给妈妈打电话 remind_at="19:00" recurrence={"frequency":"weekly","weekdays":[4]}
memo list
memo update <id> title="..." content="..."
memo toggle_pin <id>
memo toggle_done <id>
memo toggle_pause <id>

reminder set 21:00 喝水
```

Open the pages anytime:

```bash
python mcp_server.py --serve
# calendar -> http://127.0.0.1:8765/
# memo     -> http://127.0.0.1:8765/memo.html
```

Prefer an alarm without a browser tab?

```bash
python mcp_server.py --watch
```

`--watch` checks every 30 seconds and sends a desktop notification plus a
sound when a memo or reminder is due. On macOS it uses Notification Center and
`afplay`; on Windows a popup and a beep; on Linux `notify-send`.

## Memo page

The memo page keeps a whole note surface rather than a list:

- **Life / Coding** capsule to switch between personal notes and dev tasks.
- **Pin**, **done** (one occurrence) and **pause** (stop reminders) on every card.
- **Timed reminders**: `remind_at` accepts `19:00` (today, or tomorrow if that
  time has passed) or `2026-10-07 19:00`.
- **Repeating reminders**: once / daily / weekly / monthly / yearly. A repeating
  memo advances to its next occurrence when you complete it or when the alarm
  fires.
- **Link topics**: pick a note, then pick a topic in the right-hand directory;
  a dashed line connects the two. Topics live in `topics.json` and are local to
  the plugin. The default tree is `Life / Work / Fun` with a few children;
  edit `~/.calendar-plugin/topics.json` to make it yours.
- **Background**: `background.jpg` is the default; replace it with any image
  you like. The page stretches it to fill the window.

## Where your data lives

`~/.calendar-plugin/` — four plain JSON files:

- `calendar.json` — `{"days": {"2026-08-20": [{"kind","icon","text",...}]}}`
- `memos.json` — `{"memos": [...]}`
- `reminders.json` — `{"reminders": [...]}`
- `topics.json` — `{"topics": [{"topic_id","title","parent_id"}]}`

Back them up by copying the folder. Delete the folder to start over.
Nothing is ever sent anywhere.

## The liquid glass (a tiny lore)

The calendar board is a real refraction filter: the rounded-rect profile is
refracted through Snell's law, painted into an R/G displacement map, and fed
to an SVG `feDisplacementMap` so the backdrop genuinely bends behind the
glass — blur-free, color-free, only light bending at the edges.

Two traps we learned the hard way (documented in the code and in
`skills/liquid-glass`):

1. `animation: ... both` (fill-mode) pins the element to a compositor layer
   and **kills the refraction**. Never animate the glass with fill-mode `both`.
2. Displacement larger than the element height pulls the sampling out of
   bounds and **collapses the whole filter chain**. Keep displacement
   ≤ 0.75 × element height.

## Notes

- The glass effect is Chromium-desktop only (`backdrop-filter: url(#)`);
  other browsers get the clean transparent layout.
- `--watch` is the desktop alarm. The pages still work on their own: the
  calendar page polls reminders, and the memo page is fully editable.
- AD(H)D-friendly by design: one calm surface, colors stay quiet, badges are
  emoji, data is yours.

MIT License.
