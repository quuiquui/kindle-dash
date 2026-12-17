"""Chạy mỗi 15 phút trên GitHub Actions: lấy dữ liệu → vẽ ảnh ngày + đêm → gửi lên Cloudflare Worker.

Biến môi trường (GitHub Secrets): ICS_URL, TODOIST_TOKEN, WORKER_URL, DASH_KEY
Chạy thử trên máy:  python dash/main.py --local   (ghi ra day.png / night.png, không gửi đi)
"""
import os
import sys
import traceback
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

import data
import render

VN = data.VN


def log(*a):
    print(*a, flush=True)


def build_ctx(now):
    today = now.date()
    tomorrow = today + timedelta(days=1)
    monday = today - timedelta(days=today.weekday())
    ctx = {"now": now}

    # Claude + pin (từ Worker)
    state = None
    if os.environ.get("WORKER_URL") and os.environ.get("DASH_KEY"):
        try:
            state = data.get_state(os.environ["WORKER_URL"], os.environ["DASH_KEY"])
        except Exception:
            traceback.print_exc()
    ctx["battery"] = (state or {}).get("battery")
    try:
        ctx["claude"] = data.parse_claude(state, now)
    except Exception:
        traceback.print_exc()
        ctx["claude"] = None

    # Lịch
    try:
        end = max(monday + timedelta(days=6), tomorrow)
        evs = data.get_events(os.environ["ICS_URL"], min(monday, today), end)
        ctx["events"] = evs
        shifts = [e for e in evs if data.is_shift(e["title"])]
        normal = [e for e in evs if not data.is_shift(e["title"])]
        ctx["shift_today"] = next((e for e in shifts if e["day"] == today), None)
        ctx["shift_tomorrow"] = next((e for e in shifts if e["day"] == tomorrow), None)
        ctx["events_today"] = [e for e in normal if e["day"] == today]
        ctx["events_tomorrow"] = [e for e in normal if e["day"] == tomorrow]
        counts = {}
        for e in normal:
            counts[e["day"]] = counts.get(e["day"], 0) + 1
        ctx["week_counts"] = counts
    except Exception:
        traceback.print_exc()
        ctx["events"] = None

    # Todoist
    try:
        ctx["tasks"] = data.get_tasks(os.environ["TODOIST_TOKEN"], today)
    except Exception:
        traceback.print_exc()
        ctx["tasks"] = None

    # Thời tiết
    try:
        ctx["weather"] = data.get_weather()
    except Exception:
        traceback.print_exc()
        ctx["weather"] = None
    return ctx


def upload(kind, png):
    url = f"{os.environ['WORKER_URL'].rstrip('/')}/api/img?kind={kind}&key={urllib.parse.quote(os.environ['DASH_KEY'])}"
    req = urllib.request.Request(url, data=png, method="PUT",
                                 headers={"Content-Type": "image/png", "User-Agent": "kindle-dashboard/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        log(kind, "->", r.status, len(png), "bytes")


def main():
    now = datetime.now(VN)
    ctx = build_ctx(now)
    day, night = render.render_day(ctx), render.render_night(ctx)
    if "--local" in sys.argv:
        open("day.png", "wb").write(day)
        open("night.png", "wb").write(night)
        log("Đã ghi day.png, night.png")
        return
    upload("day", day)
    upload("night", night)
    errors = [k for k in ("events", "tasks", "weather") if ctx.get(k) is None]
    if errors:
        log("Cảnh báo, phần bị lỗi:", errors)


if __name__ == "__main__":
    main()
