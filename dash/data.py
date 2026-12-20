"""Lấy dữ liệu: lịch Outlook (ICS), Todoist, thời tiết, dữ liệu Claude + pin từ Worker."""
import json
import re
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import icalendar
import recurring_ical_events

VN = ZoneInfo("Asia/Ho_Chi_Minh")
LAT, LON = 10.9574, 106.8427  # Biên Hòa
UA = {"User-Agent": "kindle-dashboard/1.0"}

# Sự kiện được coi là "ca làm" nếu tên bắt đầu bằng các chữ này (không phân biệt hoa thường)
SHIFT_PREFIXES = ("ca ", "ca:", "văn phòng", "van phong")


def http_json(url, headers=None, data=None, method=None, timeout=30):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})}, data=data, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def http_bytes(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


# ---------------- Lịch Outlook ----------------
def _to_local(v, is_end=False):
    """Trả về (datetime VN, all_day)."""
    if isinstance(v, datetime):
        if v.tzinfo is None:
            v = v.replace(tzinfo=VN)  # giờ "trôi nổi": coi như giờ VN
        return v.astimezone(VN), False
    return datetime(v.year, v.month, v.day, tzinfo=VN), True


def is_shift(title):
    t = title.strip().lower()
    return t == "ca" or t.startswith(SHIFT_PREFIXES)


def get_events(ics_url, start: date, end: date):
    """Danh sách sự kiện trong [start, end], mỗi sự kiện: dict(day, start, end, all_day, title)."""
    raw = http_bytes(ics_url)
    cal = icalendar.Calendar.from_ical(raw)
    occ = recurring_ical_events.of(cal).between(
        datetime.combine(start, datetime.min.time(), VN),
        datetime.combine(end + timedelta(days=1), datetime.min.time(), VN))
    out = []
    for ev in occ:
        if str(ev.get("STATUS", "")).upper() == "CANCELLED":
            continue
        title = str(ev.get("SUMMARY", "(Không tiêu đề)")).strip()
        s, all_day = _to_local(ev.decoded("DTSTART"))
        e = ev.decoded("DTEND") if ev.get("DTEND") else None
        e = _to_local(e)[0] if e is not None else s
        # sự kiện nhiều ngày: gắn vào từng ngày nó đi qua
        d = s.date()
        last = (e - timedelta(seconds=1)).date() if e > s else d
        while d <= last:
            if start <= d <= end:
                out.append({"day": d, "start": s, "end": e, "all_day": all_day, "title": title})
            d += timedelta(days=1)
    out.sort(key=lambda x: (x["day"], not x["all_day"], x["start"]))
    return out


# ---------------- Todoist ----------------
# Dự án KHÔNG hiện trên Kindle (vẫn giữ trong Todoist để điện thoại báo).
# 6jCfFCHHPMV4crQF = dự án "Lịch ca" (nhắc "Ngủ sớm, mai ca sáng", "Chuẩn bị đi ca chiều"...)
HIDDEN_PROJECT_IDS = {"6jCfFCHHPMV4crQF"}


def get_tasks(token, today: date):
    """Việc quá hạn + hôm nay + ngày mai (bỏ dự án ẩn), theo thứ tự anh sắp trong Todoist."""
    tomorrow = today + timedelta(days=1)
    tasks, cursor = [], None
    while True:
        q = {"query": "overdue | today | tomorrow", "limit": 200}
        if cursor:
            q["cursor"] = cursor
        res = http_json("https://api.todoist.com/api/v1/tasks/filter?" + urllib.parse.urlencode(q),
                        headers={"Authorization": f"Bearer {token}"})
        tasks += res.get("results", [])
        cursor = res.get("next_cursor")
        if not cursor:
            break
    out = []
    for t in tasks:
        if t.get("project_id") in HIDDEN_PROJECT_IDS:
            continue
        due = (t.get("due") or {}).get("date")
        if not due:
            continue
        d = date.fromisoformat(due[:10])
        if d > tomorrow:
            continue
        out.append({
            "title": t.get("content", "").strip(),
            "due": d,
            "overdue": d < today,
            "priority": t.get("priority", 1),
            "day_order": t.get("day_order", -1) if t.get("day_order") is not None else -1,
            "child_order": t.get("child_order", 0),
        })
    # Thứ tự: theo ngày; trong ngày theo thứ tự kéo thả (day_order), rồi cờ ưu tiên, rồi thứ tự trong dự án
    def key(x):
        do = x["day_order"] if x["day_order"] is not None and x["day_order"] >= 0 else 10**9
        return (x["due"], do, -x["priority"], x["child_order"])
    out.sort(key=key)
    return out


# ---------------- Thời tiết ----------------
WMO = {0: "Trời quang", 1: "Ít mây", 2: "Có mây", 3: "Nhiều mây", 45: "Sương mù", 48: "Sương mù",
       51: "Mưa phùn", 53: "Mưa phùn", 55: "Mưa phùn", 61: "Mưa nhẹ", 63: "Mưa vừa", 65: "Mưa to",
       80: "Mưa rào", 81: "Mưa rào", 82: "Mưa rào to", 95: "Dông", 96: "Dông", 99: "Dông"}


def aqi_label(a):
    if a is None:
        return ""
    for lim, txt in ((50, "Tốt"), (100, "Trung bình"), (150, "Kém"), (200, "Xấu"), (300, "Rất xấu")):
        if a <= lim:
            return txt
    return "Nguy hại"


def get_weather():
    w = http_json("https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode({
        "latitude": LAT, "longitude": LON, "timezone": "Asia/Ho_Chi_Minh", "forecast_days": 3,
        "current": "temperature_2m,weather_code",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max"}))
    try:
        aq = http_json("https://air-quality-api.open-meteo.com/v1/air-quality?" + urllib.parse.urlencode({
            "latitude": LAT, "longitude": LON, "timezone": "Asia/Ho_Chi_Minh", "current": "us_aqi"}))
        aqi = aq["current"].get("us_aqi")
        aqi = round(aqi) if aqi is not None else None
    except Exception:
        aqi = None
    dly = w["daily"]
    fc = []
    for i in range(3):
        fc.append({"date": date.fromisoformat(dly["time"][i]),
                   "hi": round(dly["temperature_2m_max"][i]), "lo": round(dly["temperature_2m_min"][i]),
                   "rain": dly["precipitation_probability_max"][i] or 0})
    cur = w["current"]
    return {"temp": round(cur["temperature_2m"]), "desc": WMO.get(cur["weather_code"], ""),
            "aqi": aqi, "aqi_txt": aqi_label(aqi), "forecast": fc}


# ---------------- Worker: Claude + pin ----------------
def get_state(worker_url, key):
    return http_json(f"{worker_url.rstrip('/')}/api/state?key={urllib.parse.quote(key)}")


def _pct(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return round(v * 100) if 0 < v <= 1.0 and not float(v).is_integer() else round(v)


def _parse_time(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")).astimezone(VN)
    except ValueError:
        return None


NAMES = {"five_hour": "Phiên 5h", "seven_day": "Tuần"}


def parse_claude(state, now):
    """Chuyển JSON thô từ claude.ai thành các thanh hiển thị.
    Nhận diện theo cấu trúc dữ liệu (không theo tên mã) để chịu được việc Anthropic đổi tên."""
    c = (state or {}).get("claude")
    if not c or not isinstance(c.get("raw"), dict):
        return None
    raw = c["raw"]
    bars = []
    for k, v in raw.items():
        if not isinstance(v, dict):
            continue
        # Hạn mức tín dụng có tiền (vd. Claude Duet): có limit_dollars + daily_limit_dollars
        if v.get("limit_dollars") and v.get("used_dollars") is not None:
            p = round(100 * float(v["used_dollars"]) / float(v["limit_dollars"]))
            bars.append({"key": "credit_week", "name": "Duet tuần", "pct": p, "reset": _parse_time(v.get("resets_at"))})
            dl, dr = v.get("daily_limit_dollars"), v.get("daily_remaining_dollars")
            if dl and dr is not None:
                p = round(100 * (float(dl) - float(dr)) / float(dl))
                bars.append({"key": "credit_day", "name": "Duet 24h", "pct": max(0, min(100, p)),
                             "reset": _parse_time(v.get("daily_resets_at"))})
            continue
        if "utilization" in v and v.get("utilization") is not None:
            p = _pct(v["utilization"])
            if p is None:
                continue
            name = NAMES.get(k) or re.sub(r"^seven_day_", "Tuần ", k).replace("_", " ").title()
            bars.append({"key": k, "name": name, "pct": p, "reset": _parse_time(v.get("resets_at"))})
    order = {"seven_day": 0, "five_hour": 1, "credit_week": 2, "credit_day": 3}
    bars.sort(key=lambda b: order.get(b["key"], 9))
    week = next((b for b in bars if b["key"] == "seven_day"), None)
    pace = None
    if week and week["reset"]:
        left = (week["reset"] - now).total_seconds() / 86400
        pace = min(max(1 - left / 7, 0), 1)
    updated = datetime.fromtimestamp(c.get("updated", 0) / 1000, VN) if c.get("updated") else None
    return {"bars": bars[:4], "pace": pace, "updated": updated}
