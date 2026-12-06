#!/usr/bin/env python3
"""calendar — MCP server for the calendar/memo/reminder plugin.

Pure Python stdlib, zero dependencies. Data lives in ~/.calendar-plugin/
as plain JSON files and never leaves the machine.

Two run modes:
  python mcp_server.py            # MCP stdio server (for Claude Code)
  python mcp_server.py --serve    # serve the liquid-glass page + data, open browser
"""
import json
import os
import subprocess
import sys
import time
import threading
import webbrowser
from calendar import monthrange
from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlsplit

VERSION = "0.2.0"
# CALENDAR_DATA_DIR lets tests (and power users) point storage elsewhere.
DATA_DIR = os.environ.get("CALENDAR_DATA_DIR") or os.path.join(os.path.expanduser("~"), ".calendar-plugin")

EVENT_ICONS = {  # kind -> icon; free-text category falls back to a pin
    "work": "💼", "health": "🩺", "home": "🏠", "study": "📚",
    "fun": "🎈", "money": "💰", "birthday": "🎂", "event": "📌",
}
_memo_icon = "📝"
_remind_icon = "⏰"

_lock = threading.Lock()  # guards all file reads/writes


# ── storage ────────────────────────────────────────────────────────────────
def _path(name):
    return os.path.join(DATA_DIR, name)


def _load(name, default):
    try:
        with open(_path(name), "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _save(name, data):
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = _path(name) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, _path(name))


def _today():
    return datetime.now().strftime("%Y-%m-%d")


# ── tool logic ─────────────────────────────────────────────────────────────
def _norm_date(s):
    """'8月20日' / '8-20' / '2026-08-20' / '' -> 'YYYY-MM-DD' ('' = today)."""
    s = (s or "").strip()
    if not s:
        return _today()
    digits = "".join(ch for ch in s if ch.isdigit())
    if len(digits) == 8 and "月" not in s:  # 20260820
        return f"{digits[:4]}-{digits[4:6]}-{digits[6:]}"
    parts = [p for p in s.replace("月", "-").replace("日", "").replace("/", "-").replace(".", "-").split("-") if p]
    nums = [int(p) for p in parts if p.isdigit()]
    y, m, d = datetime.now().year, datetime.now().month, datetime.now().day
    if len(nums) == 1:
        d = nums[0]
    elif len(nums) == 2:
        m, d = nums
    elif len(nums) >= 3:
        y, m, d = nums[:3]
    try:
        return datetime(y, m, d).strftime("%Y-%m-%d")
    except ValueError:
        raise ValueError(f"bad date: {s!r}")


def _norm_time(s, base_date=None):
    """'HH:MM' / 'HHMM' / '' -> (date, 'HH:MM'); '' = no time."""
    s = (s or "").strip()
    if not s:
        return None, None
    digits = "".join(ch for ch in s if ch.isdigit())
    if len(digits) >= 3:  # '2130' -> 21:30, '14:30' -> 14:30
        hh, mm = int(digits[:2]), int(digits[-2:])
    else:
        raise ValueError(f"bad time: {s!r}")
    if not (0 <= hh < 24 and 0 <= mm < 60):
        raise ValueError(f"bad time: {s!r}")
    return base_date or _today(), f"{hh:02d}:{mm:02d}"


def _norm_when(s):
    """Reminder time: 'YYYY-MM-DD HH:MM' / 'HH:MM' (today) / '+30m' / '+2h'."""
    s = (s or "").strip()
    now = datetime.now()
    if s.startswith("+"):
        unit = s[-1].lower()
        try:
            n = int(s[1:-1])
        except ValueError:
            raise ValueError(f"bad relative time: {s!r}")
        delta = timedelta(minutes=n) if unit == "m" else timedelta(hours=n)
        t = now + delta
        return t.strftime("%Y-%m-%d %H:%M")
    if " " in s:
        date_s, time_s = s.rsplit(" ", 1)
        d = _norm_date(date_s)
        _, hm = _norm_time(time_s, d)
        return f"{d} {hm}"
    try:
        d, hm = _norm_time(s)
        return f"{d} {hm}"
    except ValueError:
        d = _norm_date(s)
        return f"{d} 09:00"  # date-only reminder fires at 9:00


def cal_add(args):
    date = _norm_date(args.get("date"))
    time_s = args.get("time")
    d, hm = _norm_time(time_s, date)
    text = (args.get("text") or "").strip()
    if not text:
        raise ValueError("text is required")
    cat = (args.get("category") or "event").strip().lower()
    icon = EVENT_ICONS.get(cat, EVENT_ICONS.get("event"))
    label = (f"{hm} {text}") if hm else text
    entry = {"kind": cat, "icon": icon, "text": label, "date": date,
             "time": hm, "added": datetime.now().strftime("%Y-%m-%d %H:%M")}
    with _lock:
        data = _load("calendar.json", {"days": {}})
        data["days"].setdefault(date, []).append(entry)
        data["days"][date].sort(key=lambda x: (x.get("time") or "99:99"))
        _save("calendar.json", data)
    return f"已加：{date}{' ' + hm if hm else ''} {icon} {label}"


def cal_list(args):
    with _lock:
        days = _load("calendar.json", {"days": {}}).get("days", {})
    if not days:
        return "还没有事件。"
    lines = []
    for d in sorted(days):
        for it in days[d]:
            lines.append(f"{d}{' ' + it.get('time', '') if it.get('time') else ''}  {it['icon']} {it['text']}")
    return "\n".join(lines)


def cal_month(args):
    month = args.get("month") or datetime.now().strftime("%Y-%m")
    with _lock:
        days = _load("calendar.json", {"days": {}}).get("days", {})
    y, m = int(month[:4]), int(month[5:7])
    first = datetime(y, m, 1)
    off = first.weekday()  # Monday = 0
    grid = []
    for i in range(42):
        d = first + timedelta(days=i - off)
        ds = d.strftime("%Y-%m-%d")
        items = days.get(ds, [])
        cell = f"{d.day:2d}" + ("" if d.month == m else " ")
        if items:
            cell += "[" + "".join(it["icon"] for it in items) + "]"
        grid.append(cell)
        if (i + 1) % 7 == 0:
            grid.append("")
    out = [f"{month}（周一开头）", "一  二  三  四  五  六  日"]
    for row in "\n".join(grid).strip().split("\n"):
        out.append(row)
    for ds in sorted(days):
        if ds.startswith(month):
            for it in days[ds]:
                out.append(f"  {ds}  {it['icon']} {it['text']}")
    return "\n".join(out)


def cal_delete(args):
    date = _norm_date(args.get("date"))
    text = (args.get("text") or "").strip()
    with _lock:
        data = _load("calendar.json", {"days": {}})
        items = data["days"].get(date, [])
        kept = [it for it in items if not (text and text in it["text"])]
        removed = len(items) - len(kept)
        data["days"][date] = kept
        if not kept:
            data["days"].pop(date, None)
        _save("calendar.json", data)
    return f"删掉 {removed} 条" if removed else "没找到匹配的事件。"


# ── memo: recurrence + status (ported from the home memo tool) ─────────────
FREQUENCIES = {"once", "daily", "weekly", "monthly", "yearly"}
MEMO_CATEGORIES = {"memo", "dev"}


def normalize_recurrence(value):
    if value is None or value == "" or value == "once":
        return None
    if isinstance(value, str):
        value = {"frequency": value}
    if not isinstance(value, dict):
        raise ValueError("recurrence must be an object")
    frequency = value.get("frequency", "once")
    if frequency not in FREQUENCIES:
        raise ValueError("recurrence must be once/daily/weekly/monthly/yearly")
    if frequency == "once":
        return None
    rule = {"frequency": frequency}
    if frequency == "weekly":
        weekdays = value.get("weekdays")
        if not isinstance(weekdays, list) or not weekdays:
            raise ValueError("weekly recurrence needs at least one weekday")
        if any(type(day) is not int or day < 0 or day > 6 for day in weekdays):
            raise ValueError("weekdays must be 0 (Monday) to 6 (Sunday)")
        rule["weekdays"] = sorted(set(weekdays))
    elif frequency == "monthly":
        day = value.get("day")
        if type(day) is not int or not 1 <= day <= 31:
            raise ValueError("monthly day must be 1 to 31")
        rule["day"] = day
    elif frequency == "yearly":
        month = value.get("month")
        day = value.get("day")
        if type(month) is not int or not 1 <= month <= 12:
            raise ValueError("yearly month must be 1 to 12")
        if type(day) is not int or not 1 <= day <= 31:
            raise ValueError("yearly day must be 1 to 31")
        if day > monthrange(2024, month)[1]:
            raise ValueError("that month/day does not exist")
        rule["month"] = month
        rule["day"] = day
    return rule


def occurs_on(day, rule):
    frequency = rule["frequency"]
    if frequency == "daily":
        return True
    if frequency == "weekly":
        return day.weekday() in rule["weekdays"]
    if frequency == "monthly":
        return day.day == rule["day"]
    return day.month == rule["month"] and day.day == rule["day"]


def next_occurrence(start_at, rule, after):
    start = datetime.strptime(start_at, "%Y-%m-%d %H:%M")
    day = max(start.date(), after.date())
    for offset in range(366 * 5 + 1):
        current = day + timedelta(days=offset)
        if not occurs_on(current, rule):
            continue
        candidate = datetime.combine(current, start.time())
        if candidate >= start and candidate > after:
            return candidate
    raise ValueError("no next occurrence within five years")


def recurrence_label(rule):
    if not rule:
        return "once"
    frequency = rule["frequency"]
    if frequency == "daily":
        return "daily"
    if frequency == "weekly":
        return "weekly"
    if frequency == "monthly":
        return f"monthly on {rule['day']}"
    return f"yearly on {rule['month']}-{rule['day']}"


def _norm_remind_at(raw):
    if raw is None:
        return None
    raw = str(raw).strip()
    if not raw:
        return None
    now = datetime.now()
    try:
        if len(raw) == 5:  # HH:MM
            h, m = (int(x) for x in raw.split(":"))
            dt = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if dt <= now:
                dt += timedelta(days=1)
        else:
            dt = datetime.strptime(raw, "%Y-%m-%d %H:%M")
    except (ValueError, TypeError):
        raise ValueError("remind_at must be HH:MM or YYYY-MM-DD HH:MM")
    return dt.strftime("%Y-%m-%d %H:%M")


def _apply_schedule(memo, remind_at, recurrence):
    normalized = _norm_remind_at(remind_at)
    rule = normalize_recurrence(recurrence)
    if rule and not normalized:
        raise ValueError("a repeating reminder needs a time")
    current_start = memo.get("repeat_start_at", memo.get("remind_at"))
    if normalized == current_start and rule == memo.get("recurrence"):
        return
    if not normalized:
        for key in ("remind_at", "remind_status", "recurrence", "repeat_start_at",
                    "last_fired_at", "completed_occurrence_at"):
            memo.pop(key, None)
        return
    if rule:
        next_at = next_occurrence(normalized, rule, datetime.now())
        memo["repeat_start_at"] = normalized
        memo["recurrence"] = rule
        memo["remind_at"] = next_at.strftime("%Y-%m-%d %H:%M")
    else:
        memo.pop("recurrence", None)
        memo.pop("repeat_start_at", None)
        memo["remind_at"] = normalized
    memo["remind_status"] = "pending"
    memo.pop("last_fired_at", None)
    memo.pop("completed_occurrence_at", None)


def _memo_set_done(memo, done, now=None):
    now = now or datetime.now()
    if done and memo.get("done"):
        return False
    if done and memo.get("recurrence") and memo.get("remind_at"):
        last_fired = memo.get("last_fired_at")
        completed = memo.get("completed_occurrence_at", "")
        target = last_fired if last_fired and last_fired > completed else memo["remind_at"]
        start = memo.get("repeat_start_at", target)
        after = max(now, datetime.strptime(target, "%Y-%m-%d %H:%M"))
        memo["remind_at"] = next_occurrence(start, memo["recurrence"], after).strftime("%Y-%m-%d %H:%M")
        memo["completed_occurrence_at"] = target
        memo["remind_status"] = "pending"
    memo["done"] = bool(done)
    if not memo.get("recurrence"):
        if done:
            memo["completed_at"] = now.strftime("%Y-%m-%d %H:%M")
        else:
            memo.pop("completed_at", None)
    if not done:
        memo["paused"] = False
    memo["updated_at"] = now.strftime("%Y-%m-%d %H:%M")
    return True


def _memo_set_paused(memo, paused, now=None):
    now = now or datetime.now()
    memo["paused"] = bool(paused)
    if paused:
        memo["last_paused_at"] = now.strftime("%Y-%m-%d %H:%M")
    else:
        memo["done"] = False
        if memo.get("recurrence") and memo.get("remind_at"):
            start = memo.get("repeat_start_at", memo["remind_at"])
            memo["remind_at"] = next_occurrence(start, memo["recurrence"], now).strftime("%Y-%m-%d %H:%M")
            memo["remind_status"] = "pending"
    memo["updated_at"] = now.strftime("%Y-%m-%d %H:%M")


def _memo_id():
    return datetime.now().strftime("%Y%m%d%H%M%S") + os.urandom(2).hex()


def _load_memos():
    return _load("memos.json", {"memos": []}).get("memos", [])


def _save_memos(memos):
    _save("memos.json", {"memos": memos})


def _find_memo(memos, memo_id):
    for memo in memos:
        if str(memo.get("id")) == str(memo_id):
            return memo
    return None


def _memo_from_payload(args):
    title = (args.get("title") or "").strip()
    content = (args.get("content") or "").strip()
    if not title and not content:
        raise ValueError("title or content is required")
    category = (args.get("category") or "memo").strip().lower()
    if category not in MEMO_CATEGORIES:
        category = "memo"
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    memo = {
        "id": _memo_id(),
        "title": title or content[:20],
        "content": content,
        "outcome": (args.get("outcome") or "").strip(),
        "category": category,
        "pinned": False,
        "done": False,
        "paused": False,
        "created_at": now,
        "updated_at": now,
    }
    tag = (args.get("tag") or "").strip()
    if tag:
        memo["tag"] = tag
    if args.get("topic_id"):
        memo["topic_id"] = str(args["topic_id"])
    _apply_schedule(memo, args.get("remind_at"), args.get("recurrence"))
    return memo


def memo_add(args):
    memo = _memo_from_payload(args)
    with _lock:
        memos = _load_memos()
        memos.append(memo)
        _save_memos(memos)
    extra = f" ({memo['remind_at']}, {recurrence_label(memo.get('recurrence'))})" if memo.get("remind_at") else ""
    return f"Saved memo: {memo['title']}{extra}"


def memo_update(args):
    memo_id = args.get("memo_id") or args.get("id")
    if memo_id is None:
        raise ValueError("memo_id is required")
    with _lock:
        memos = _load_memos()
        memo = _find_memo(memos, memo_id)
        if not memo:
            raise ValueError(f"memo {memo_id} not found")
        for key in ("title", "content", "outcome"):
            if key in args and args[key] is not None:
                memo[key] = str(args[key]).strip()
        if "category" in args and args["category"] in MEMO_CATEGORIES:
            memo["category"] = args["category"]
        if "topic_id" in args:
            if args["topic_id"]:
                memo["topic_id"] = str(args["topic_id"])
            else:
                memo.pop("topic_id", None)
        if "remind_at" in args or "recurrence" in args:
            _apply_schedule(
                memo,
                args.get("remind_at", memo.get("repeat_start_at") or memo.get("remind_at")),
                args.get("recurrence", memo.get("recurrence")),
            )
        memo["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        _save_memos(memos)
    return f"Updated memo: {memo['title']}"


def memo_list(args):
    memos = _load_memos()
    category = args.get("category")
    if category:
        memos = [m for m in memos if (m.get("category") or "memo") == category]
    if not memos:
        return "No memos yet."
    memos = sorted(memos, key=lambda m: (
        bool(m.get("done") or m.get("paused")),
        not bool(m.get("pinned")),
        m.get("updated_at", ""),
    ))
    lines = []
    for m in memos:
        mark = "☑" if m.get("done") else "⏸" if m.get("paused") else "•"
        when = f" ⏰{m['remind_at']}" if m.get("remind_at") else ""
        lines.append(f"{mark} #{m['id']} {m['title']}{when}" + (f" — {m['content']}" if m.get("content") else ""))
    return "\n".join(lines)


def memo_set_state(args, key):
    memo_id = args.get("memo_id") or args.get("id")
    if memo_id is None:
        raise ValueError("memo_id is required")
    with _lock:
        memos = _load_memos()
        memo = _find_memo(memos, memo_id)
        if not memo:
            raise ValueError(f"memo {memo_id} not found")
        if key == "pinned":
            memo["pinned"] = not bool(memo.get("pinned"))
        elif key == "done":
            _memo_set_done(memo, not bool(memo.get("done")))
        elif key == "paused":
            _memo_set_paused(memo, not bool(memo.get("paused")))
        memo["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        _save_memos(memos)
    return f"{memo['title']}: {key}={memo.get(key)}"


def memo_delete(args):
    memo_id = args.get("memo_id") or args.get("id")
    if memo_id is None:
        raise ValueError("memo_id is required")
    with _lock:
        memos = _load_memos()
        kept = [m for m in memos if str(m.get("id")) != str(memo_id)]
        _save_memos(kept)
    return f"Deleted memo {memo_id}."


# ── local topics for the memo Link view ────────────────────────────────────
DEFAULT_TOPICS = [
    {"topic_id": "life", "title": "Life", "parent_id": None},
    {"topic_id": "life-home", "title": "Home", "parent_id": "life"},
    {"topic_id": "life-health", "title": "Health", "parent_id": "life"},
    {"topic_id": "life-people", "title": "People", "parent_id": "life"},
    {"topic_id": "work", "title": "Work", "parent_id": None},
    {"topic_id": "work-projects", "title": "Projects", "parent_id": "work"},
    {"topic_id": "work-learning", "title": "Learning", "parent_id": "work"},
    {"topic_id": "fun", "title": "Fun", "parent_id": None},
    {"topic_id": "fun-books", "title": "Books", "parent_id": "fun"},
    {"topic_id": "fun-movies", "title": "Movies", "parent_id": "fun"},
]


def _load_topics_raw():
    data = _load("topics.json", None)
    if not data or not data.get("topics"):
        data = {"topics": DEFAULT_TOPICS}
        try:
            _save("topics.json", data)
        except OSError:
            pass
    return data.get("topics", [])


def _topic_tree():
    raw = _load_topics_raw()
    by_id = {t["topic_id"]: t for t in raw if t.get("topic_id")}
    out = []
    for node in raw:
        tid = node.get("topic_id")
        if not tid:
            continue
        path = []
        seen = set()
        current = node
        while current and current.get("topic_id") and current["topic_id"] not in seen:
            seen.add(current["topic_id"])
            path.append({"topic_id": current["topic_id"], "title": current.get("title", "")})
            parent = current.get("parent_id")
            current = by_id.get(parent) if parent else None
        path.reverse()
        item = dict(node)
        item["path"] = path or [{"topic_id": tid, "title": node.get("title", "")}]
        item["depth"] = max(0, len(item["path"]) - 1)
        out.append(item)
    return out


def _decorate_memo(memo, topics):
    item = dict(memo)
    item.setdefault("category", "memo")
    item.setdefault("pinned", False)
    item.setdefault("done", False)
    item.setdefault("paused", False)
    item.setdefault("updated_at", item.get("created_at") or item.get("created") or "")
    item.setdefault("created_at", item.get("created") or item["updated_at"])
    if item.get("topic_id"):
        topic = next((t for t in topics if t["topic_id"] == item["topic_id"]), None)
        item["topic_path"] = " / ".join(part["title"] for part in topic["path"]) if topic else item.get("topic_path", "")
    return item


# ── due items + desktop alarm ──────────────────────────────────────────────
def _now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def due_items(now=None):
    now_s = (now or datetime.now()).strftime("%Y-%m-%d %H:%M")
    due = []
    with _lock:
        for r in _load("reminders.json", {"reminders": []}).get("reminders", []):
            if not r.get("fired") and r.get("when", "9999") <= now_s:
                due.append({"kind": "reminder", "id": r.get("id"),
                            "text": r.get("text", ""), "when": r.get("when", "")})
        for m in _load_memos():
            if m.get("paused"):
                continue
            if m.get("done") and not m.get("recurrence"):
                continue
            if not m.get("remind_at") or m.get("remind_status") == "done":
                continue
            if m["remind_at"] <= now_s:
                due.append({"kind": "memo", "id": m.get("id"),
                            "text": m.get("title", ""), "when": m["remind_at"]})
    return due


def fire_item(kind, item_id, now=None):
    now = now or datetime.now()
    now_s = now.strftime("%Y-%m-%d %H:%M")
    with _lock:
        if kind == "reminder":
            data = _load("reminders.json", {"reminders": []})
            for r in data["reminders"]:
                if str(r.get("id")) == str(item_id):
                    r["fired"] = True
            _save("reminders.json", data)
        elif kind == "memo":
            memos = _load_memos()
            for m in memos:
                if str(m.get("id")) != str(item_id):
                    continue
                if m.get("recurrence") and m.get("done"):
                    m["done"] = False
                    m.pop("completed_at", None)
                m["last_fired_at"] = now_s
                m["remind_status"] = "done"
                if m.get("recurrence"):
                    start = m.get("repeat_start_at", m.get("remind_at"))
                    try:
                        m["remind_at"] = next_occurrence(start, m["recurrence"], now).strftime("%Y-%m-%d %H:%M")
                        m["remind_status"] = "pending"
                    except ValueError:
                        pass
                m["updated_at"] = now_s
            _save_memos(memos)
    return True


def fire_due(now=None):
    fired = due_items(now)
    for item in fired:
        fire_item(item["kind"], item["id"], now)
    return fired


def _notify(title, text):
    if os.environ.get("CALENDAR_NO_NOTIFY"):
        return
    try:
        if sys.platform == "darwin":
            script = "on run argv\n display notification (item 2 of argv) with title (item 1 of argv)\nend run"
            subprocess.Popen(["osascript", "-e", script, title, text],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            sound = "/System/Library/Sounds/Glass.aiff"
            if os.path.exists(sound):
                subprocess.Popen(["afplay", sound],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif sys.platform.startswith("win"):
            import winsound
            winsound.MessageBeep()
            ps = ("[System.Reflection.Assembly]::LoadWithPartialName('System.Windows.Forms') | Out-Null; "
                  "[System.Windows.Forms.MessageBox]::Show($args[0], $args[1])")
            subprocess.Popen(["powershell", "-NoProfile", "-Command", ps, text, title],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen(["notify-send", title, text],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def run_watch(interval=30):
    print(f"calendar --watch: checking every {interval}s (Ctrl+C to stop)")
    try:
        while True:
            for item in fire_due():
                label = "⏰ reminder" if item["kind"] == "reminder" else "📝 memo"
                line = f"{label} {item['when']} {item['text']}"
                print("\a" + line, flush=True)
                _notify("Calendar", f"{item['when']} {item['text']}")
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\nbye")


def rem_set(args):
    when = _norm_when(args.get("when") or args.get("time") or args.get("date"))
    text = (args.get("text") or "提醒").strip()
    with _lock:
        data = _load("reminders.json", {"reminders": []})
        data["reminders"].append({
            "id": len(data["reminders"]) + 1,
            "when": when, "text": text, "fired": False,
            "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
        })
        _save("reminders.json", data)
    return f"已设：{_remind_icon} {when} {text}（打开 glass-calendar 页面到点会弹窗）"


def rem_due(args):
    with _lock:
        rems = _load("reminders.json", {"reminders": []}).get("reminders", [])
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    due = [r for r in rems if r["when"] <= now and not r["fired"]]
    if not due:
        return "现在没有到点的提醒。"
    return "\n".join(f"{_remind_icon} {r['when']} {r['text']}  ← 到点啦" for r in due)


def rem_list(args):
    with _lock:
        rems = _load("reminders.json", {"reminders": []}).get("reminders", [])
    if not rems:
        return "还没有提醒。"
    return "\n".join(
        f"{_remind_icon} #{r['id']} {r['when']} {r['text']}" + (" ✅已弹" if r["fired"] else "")
        for r in sorted(rems, key=lambda r: r["when"]))


def rem_delete(args):
    try:
        rid = int(args.get("id"))
    except (TypeError, ValueError):
        raise ValueError("id is required")
    with _lock:
        data = _load("reminders.json", {"reminders": []})
        data["reminders"] = [r for r in data["reminders"] if r["id"] != rid]
        _save("reminders.json", data)
    return f"删掉 #{rid}。"


TOOLS = {
    "calendar": {
        "description": "Add / list / month-view / delete calendar events. "
                       "Local JSON storage, nothing leaves the machine.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string",
                           "enum": ["add", "list", "month", "delete"],
                           "description": "add: needs date+text; list: all events; "
                                          "month: needs month like 2026-08; delete: date+text"},
                "date": {"type": "string",
                         "description": "YYYY-MM-DD, or loose like 8月20日 / 8-20 (empty = today)"},
                "time": {"type": "string", "description": "HH:MM"},
                "text": {"type": "string", "description": "what the event is"},
                "category": {"type": "string",
                             "description": "work/health/home/study/fun/money/birthday (picks the emoji)"},
                "month": {"type": "string", "description": "YYYY-MM"},
            },
            "required": ["action"],
        },
    },
    "memo": {
        "description": "Local memos: add / list / update / delete / pin / done / pause, "
                       "with optional timed and repeating reminders. Nothing leaves the machine.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string",
                           "enum": ["add", "list", "update", "delete", "toggle_pin",
                                    "toggle_done", "toggle_pause", "done"]},
                "memo_id": {"type": "string", "description": "memo id for update/delete/toggles"},
                "id": {"type": "string", "description": "legacy alias for memo_id"},
                "title": {"type": "string"},
                "content": {"type": "string"},
                "outcome": {"type": "string"},
                "category": {"type": "string", "enum": ["memo", "dev"]},
                "tag": {"type": "string"},
                "topic_id": {"type": "string"},
                "remind_at": {"type": "string",
                              "description": "HH:MM (today, or tomorrow if passed) or YYYY-MM-DD HH:MM"},
                "recurrence": {"type": "object",
                               "description": "{frequency:'once'|'daily'|'weekly'|'monthly'|'yearly', "
                                              "weekdays:[0-6] for weekly, day:1-31, month:1-12}"},
            },
            "required": ["action"],
        },
    },
    "reminder": {
        "description": "Set / list / delete timed reminders. Due reminders pop up on the "
                       "glass-calendar page, or ring on the desktop with --watch.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["set", "due", "list", "delete"]},
                "when": {"type": "string",
                         "description": "YYYY-MM-DD HH:MM, or HH:MM (today), or +30m / +2h"},
                "text": {"type": "string"},
                "id": {"type": "integer"},
            },
            "required": ["action"],
        },
    },
}


def call_tool(name, args):
    args = args or {}
    if name == "calendar":
        return {"add": cal_add, "list": cal_list, "month": cal_month,
                "delete": cal_delete}[args.get("action", "list")](args)
    if name == "memo":
        action = args.get("action", "list")
        if action == "add":
            return memo_add(args)
        if action == "list":
            return memo_list(args)
        if action == "update":
            return memo_update(args)
        if action == "delete":
            return memo_delete(args)
        if action == "toggle_pin":
            return memo_set_state(args, "pinned")
        if action in ("toggle_done", "done"):
            return memo_set_state(args, "done")
        if action == "toggle_pause":
            return memo_set_state(args, "paused")
        raise ValueError(f"unknown memo action: {action}")
    if name == "reminder":
        return {"set": rem_set, "due": rem_due, "list": rem_list,
                "delete": rem_delete}[args.get("action", "list")](args)
    raise ValueError(f"unknown tool: {name}")


# ── MCP stdio transport ────────────────────────────────────────────────────
def _send(obj):
    # Write UTF-8 bytes to the buffer directly: on Windows the console
    # codepage (GBK) would crash on emoji, and MCP transport is UTF-8 bytes.
    sys.stdout.buffer.write((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()


def run_mcp():
    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            break
        try:
            msg = json.loads(line.decode("utf-8"))
        except ValueError:
            continue
        method = msg.get("method")
        rid = msg.get("id")
        if method == "initialize":
            _send({"jsonrpc": "2.0", "id": rid, "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "calendar", "version": VERSION}}})
        elif method == "ping":
            _send({"jsonrpc": "2.0", "id": rid, "result": {}})
        elif method == "tools/list":
            _send({"jsonrpc": "2.0", "id": rid, "result": {
                "tools": [{"name": n, **t} for n, t in TOOLS.items()]}})
        elif method == "tools/call":
            try:
                text = call_tool(msg["params"]["name"], msg["params"].get("arguments"))
                _send({"jsonrpc": "2.0", "id": rid,
                       "result": {"content": [{"type": "text", "text": str(text)}]}})
            except Exception as e:  # tool errors are results, not protocol errors
                _send({"jsonrpc": "2.0", "id": rid, "result": {
                    "content": [{"type": "text", "text": f"⚠️ {e}"}], "isError": True}})
        elif rid is None:
            pass  # notification
        else:
            _send({"jsonrpc": "2.0", "id": rid,
                   "error": {"code": -32601, "message": f"unknown method {method}"}})


# ── serve mode: local pages + data + fire-back ─────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_FILES = {
    "glass-calendar.html": "text/html; charset=utf-8",
    "memo.html": "text/html; charset=utf-8",
    "memo-workspace.js": "application/javascript; charset=utf-8",
    "memo-workspace.css": "text/css; charset=utf-8",
    "memo-page.css": "text/css; charset=utf-8",
    "memo-app.js": "application/javascript; charset=utf-8",
    "entry-editor.css": "text/css; charset=utf-8",
    "entry-editor-stationery.css": "text/css; charset=utf-8",
    "topic-tree-picker.css": "text/css; charset=utf-8",
    "topic-tree-picker.js": "application/javascript; charset=utf-8",
    "background.jpg": "image/jpeg",
}


def _serve_app(port):
    import http.server

    class Handler(http.server.BaseHTTPRequestHandler):
        def _send(self, body, content_type, code=200):
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code=200):
            self._send(json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                       "application/json; charset=utf-8", code)

        def _file(self, name, content_type):
            path = os.path.join(BASE_DIR, name)
            if not os.path.isfile(path):
                return self._json({"error": "not found"}, 404)
            with open(path, "rb") as f:
                self._send(f.read(), content_type)

        def _static(self, name):
            if name in STATIC_FILES:
                return self._file(name, STATIC_FILES[name])
            if name.startswith("assets/") and ".." not in name:
                return self._file(name, "image/png")
            return self._json({"error": "not found"}, 404)

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n).decode("utf-8") if n else "{}"
            return json.loads(raw or "{}")

        def _memo_json(self, memo):
            return _decorate_memo(memo, _topic_tree())

        def do_GET(self):
            parsed = urlsplit(self.path)
            path = parsed.path
            if path in ("/", "/index.html", "/glass-calendar.html"):
                return self._file("glass-calendar.html", "text/html; charset=utf-8")
            if path in ("/memo", "/memo.html"):
                return self._file("memo.html", "text/html; charset=utf-8")
            if path == "/api/memos":
                query = parse_qs(parsed.query)
                category = (query.get("category") or [""])[0]
                memos = _load_memos()
                if category:
                    memos = [m for m in memos if (m.get("category") or "memo") == category]
                topics = _topic_tree()
                return self._json({"ok": True, "memos": [_decorate_memo(m, topics) for m in memos]})
            if path == "/memos.json":
                topics = _topic_tree()
                return self._json({"memos": [_decorate_memo(m, topics) for m in _load_memos()]})
            if path == "/api/topics":
                return self._json({"ok": True, "topics": _topic_tree()})
            if path == "/topics.json":
                return self._json({"topics": _topic_tree()})
            if path == "/api/due":
                return self._json({"ok": True, "items": due_items()})
            if path == "/calendar.json":
                with _lock:
                    return self._json(_load("calendar.json", {"days": {}}))
            if path == "/reminders.json":
                with _lock:
                    return self._json(_load("reminders.json", {"reminders": []}))
            if path.startswith("/") and ".." not in path:
                return self._static(path.lstrip("/"))
            self._json({"error": "not found"}, 404)

        def do_POST(self):
            path = urlsplit(self.path).path
            try:
                if path == "/api/memos":
                    memo = _memo_from_payload(self._body())
                    with _lock:
                        memos = _load_memos()
                        memos.append(memo)
                        _save_memos(memos)
                    return self._json({"ok": True, "memo": self._memo_json(memo)})
                if path == "/api/fire":
                    body = self._body()
                    fire_item(body.get("kind", "reminder"), body.get("id"))
                    return self._json({"ok": True})
            except Exception as e:
                return self._json({"ok": False, "error": str(e)}, 400)
            self._json({"error": "not found"}, 404)

        def do_PUT(self):
            path = urlsplit(self.path).path
            if path.startswith("/api/memos/"):
                memo_id = path.rsplit("/", 1)[-1]
                try:
                    body = self._body()
                    body["memo_id"] = memo_id
                    memo_update(body)
                    with _lock:
                        memo = _find_memo(_load_memos(), memo_id)
                    return self._json({"ok": True, "memo": self._memo_json(memo or {})})
                except Exception as e:
                    return self._json({"ok": False, "error": str(e)}, 400)
            self._json({"error": "not found"}, 404)

        def do_PATCH(self):
            path = urlsplit(self.path).path
            if path.startswith("/api/memos/"):
                memo_id = path.rsplit("/", 1)[-1]
                try:
                    body = self._body()
                    with _lock:
                        memos = _load_memos()
                        memo = _find_memo(memos, memo_id)
                        if not memo:
                            raise ValueError(f"memo {memo_id} not found")
                        if "done" in body:
                            _memo_set_done(memo, bool(body["done"]))
                        elif "paused" in body:
                            _memo_set_paused(memo, bool(body["paused"]))
                        else:
                            memo["pinned"] = not bool(memo.get("pinned"))
                        memo["updated_at"] = _now_str()
                        _save_memos(memos)
                    return self._json({"ok": True, "memo": self._memo_json(memo)})
                except Exception as e:
                    return self._json({"ok": False, "error": str(e)}, 400)
            self._json({"error": "not found"}, 404)

        def do_DELETE(self):
            path = urlsplit(self.path).path
            if path.startswith("/api/memos/"):
                memo_id = path.rsplit("/", 1)[-1]
                with _lock:
                    memos = [m for m in _load_memos() if str(m.get("id")) != str(memo_id)]
                    _save_memos(memos)
                return self._json({"ok": True})
            self._json({"error": "not found"}, 404)

        def log_message(self, *a):
            pass  # quiet

    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/"
    print(f"calendar -> {url}  |  memo -> {url}memo.html  (Ctrl+C to quit)")
    if not os.environ.get("CALENDAR_NO_BROWSER"):
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("bye")


# ── entry ──────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    args = sys.argv[1:]
    if "--serve" in args:
        port = 8765
        for i, a in enumerate(args):
            if a.startswith("--port="):
                port = int(a.split("=", 1)[1])
        _serve_app(port)
    elif "--watch" in args:
        interval = 30
        for a in args:
            if a.startswith("--interval="):
                interval = max(5, int(a.split("=", 1)[1]))
        run_watch(interval)
    elif "--version" in args:
        print(VERSION)
    else:
        run_mcp()
