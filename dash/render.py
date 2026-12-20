"""Vẽ ảnh dashboard cho Kindle PW5 (1236x1648, PNG xám 8-bit)."""
import io
import os
from datetime import timedelta
from PIL import Image, ImageDraw, ImageFont
import clock
from amlich import solar_to_lunar, can_chi_ngay, can_chi_nam, can_chi_thang

W, H = 1236, 1648
M = 56
FD = os.path.join(os.path.dirname(__file__), "fonts")
_fc = {}
def F(size, w="Regular"):
    k = (size, w)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(os.path.join(FD, f"Inter-{w}.otf"), size)
    return _fc[k]

BLACK, DARK, MID = 0, 60, 120
THU = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]
THU_NGAN = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]


def fit(d, text, font, maxw):
    if d.textlength(text, font=font) <= maxw:
        return text
    while text and d.textlength(text + "…", font=font) > maxw:
        text = text[:-1]
    return text + "…"


def bar(d, x, y, w, h, pct, pace=None):
    d.rounded_rectangle([x, y, x + w, y + h], radius=h // 2, outline=BLACK, width=3, fill=255)
    fw = int(w * min(max(pct, 0), 100) / 100)
    if fw > h:
        d.rounded_rectangle([x, y, x + fw, y + h], radius=h // 2, fill=BLACK)
    if pace is not None:
        px = x + int(w * pace)
        d.rectangle([px - 3, y - 8, px + 3, y + h + 8], fill=BLACK)
        d.rectangle([px - 1, y - 6, px + 1, y + h + 6], fill=255)


def section(d, y, title, size=30):
    d.text((M, y), title, font=F(size, "Bold"), fill=BLACK)
    d.line([M, y + size + 16, W - M, y + size + 16], fill=BLACK, width=3)
    return y + size + 34


def hm(dt):
    return f"{dt.hour:02d}:{dt.minute:02d}"


def shift_text(sh):
    if not sh:
        return None
    dur = (sh["end"] - sh["start"]).total_seconds()
    t = sh["title"].upper()
    if sh["all_day"] or dur >= 23 * 3600 or " OFF" in t or " PQ0" in t:
        return sh["title"]
    return f"{sh['title']} {sh['start'].hour}:{sh['start'].minute:02d}–{sh['end'].hour}:{sh['end'].minute:02d}"


def tet_countdown(day, max_days=120):
    d = day
    for _ in range(400):
        l = solar_to_lunar(d.day, d.month, d.year)
        if l[0] == 1 and l[1] == 1 and not l[3]:
            n = (d - day).days
            if n == 0:
                return "Chúc mừng năm mới!"
            return f"Còn {n} ngày đến Tết ({d:%d/%m})" if n <= max_days else None
        d += timedelta(days=1)
    return None


def due_label(due, today):
    if due < today:
        return "Quá hạn"
    if due == today:
        return "Hôm nay"
    if due == today + timedelta(days=1):
        return "Ngày mai"
    return f"{due:%d/%m}"


def to_png(img):
    b = io.BytesIO()
    img.save(b, format="PNG")
    return b.getvalue()


def render_day(ctx):
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    now, today = ctx["now"], ctx["now"].date()
    ld, lm, ly, _ = solar_to_lunar(today.day, today.month, today.year)
    wx = ctx.get("weather")

    # ----- Đầu trang -----
    clock.DAY.draw_colon(d)   # Kindle tự vẽ 4 chữ số giờ:phút vào ô này mỗi phút
    y = 36
    d.text((M, y), THU[today.weekday()], font=F(44, "SemiBold"), fill=DARK)
    d.text((M, y + 50), f"{today:%d/%m/%Y}", font=F(96, "Bold"), fill=BLACK)
    d.text((M, y + 162), f"Âm lịch {ld}/{lm} · ngày {can_chi_ngay(today.day, today.month, today.year)} · tháng {can_chi_thang(lm, ly)}",
           font=F(32), fill=DARK)
    if ctx.get("battery") is not None:
        d.text((W - M, y - 14), f"Pin Kindle {ctx['battery']}%", font=F(22), fill=MID, anchor="ra")
    if wx:
        d.text((W - M, y + 124), f"{wx['temp']}° · {wx['desc']}", font=F(28, "SemiBold"), fill=DARK, anchor="ra")
        if wx["aqi"] is not None:
            d.text((W - M, y + 162), f"AQI {wx['aqi']} · {wx['aqi_txt']}", font=F(28, "SemiBold"), fill=DARK, anchor="ra")
    else:
        d.text((W - M, y + 124), "Lỗi thời tiết", font=F(26), fill=MID, anchor="ra")

    if ctx.get("events") is None:
        line2 = "⚠ Không đọc được lịch"
    else:
        line2 = shift_text(ctx.get("shift_today")) or "Chưa có ca hôm nay"
    f2 = F(34, "Bold")
    d.rounded_rectangle([M, y + 214, M + 48 + d.textlength(line2, font=f2), y + 270], radius=12, fill=BLACK)
    d.text((M + 24, y + 222), line2, font=f2, fill=255)
    tet = tet_countdown(today)
    if tet:
        d.text((W - M, y + 224), tet, font=F(28, "SemiBold"), fill=DARK, anchor="ra")
    y += 296
    d.line([M, y, W - M, y], fill=BLACK, width=4)

    # ----- Dải tuần -----
    y += 22
    monday = today - timedelta(days=today.weekday())
    cw = (W - 2 * M) // 7
    counts = ctx.get("week_counts", {})
    for i in range(7):
        day = monday + timedelta(days=i)
        x = M + i * cw
        ldd, lmm, _, _ = solar_to_lunar(day.day, day.month, day.year)
        is_today = day == today
        if is_today:
            d.rounded_rectangle([x + 4, y - 4, x + cw - 4, y + 196], radius=18, fill=BLACK)
        fg = 255 if is_today else BLACK
        cx = x + cw // 2
        d.text((cx, y + 6), THU_NGAN[i], font=F(30, "SemiBold"), fill=fg, anchor="ma")
        d.text((cx, y + 44), str(day.day), font=F(64, "Bold"), fill=fg, anchor="ma")
        special = ldd in (1, 15)
        lunar_txt = f"{ldd}/{lmm}" if special or i == 0 else str(ldd)
        d.text((cx, y + 120), lunar_txt, font=F(28, "Bold" if special else "Regular"),
               fill=(255 if is_today else MID), anchor="ma")
        n = counts.get(day, 0)
        for k in range(min(n, 4)):
            dx = cx - (min(n, 4) - 1) * 10 + k * 20
            d.ellipse([dx - 6, y + 166, dx + 6, y + 178], fill=fg)
    y += 222

    # ----- Lịch hôm nay / ngày mai -----
    y = section(d, y, "LỊCH", 34)
    ev_font, t_font = F(38), F(38, "Bold")
    for label, items, cap in (("Hôm nay", ctx.get("events_today", []), 4),
                              ("Ngày mai", ctx.get("events_tomorrow", []), 3)):
        d.text((M, y), label, font=F(30, "Bold"), fill=DARK)
        y += 44
        if ctx.get("events") is None:
            d.text((M + 20, y), "⚠ Lỗi đọc lịch Outlook", font=F(34), fill=MID)
            y += 52
        elif not items:
            d.text((M + 20, y), "Không có sự kiện", font=F(34), fill=MID)
            y += 52
        for ev in items[:cap]:
            d.text((M + 20, y), "Cả ngày" if ev["all_day"] else hm(ev["start"]),
                   font=F(30, "Bold") if ev["all_day"] else t_font, fill=BLACK)
            d.text((M + 190, y), fit(d, ev["title"], ev_font, W - M - (M + 190)), font=ev_font, fill=BLACK)
            y += 54
        if len(items) > cap:
            d.text((M + 190, y - 6), f"+{len(items) - cap} sự kiện khác", font=F(26), fill=MID)
            y += 34
        y += 12

    # ----- Việc cần làm -----
    # Khối Claude chỉ hiện khi số liệu còn mới (PC đang mở). Cũ quá 35 phút → ẩn, nhường chỗ.
    c = ctx.get("claude")
    show_claude = bool(c and c["bars"] and c["updated"] and now - c["updated"] <= timedelta(minutes=35))
    claude_top = H - 330 if show_claude else H - 162
    y = section(d, y, "VIỆC CẦN LÀM", 30)
    tasks = ctx.get("tasks")
    if tasks is None:
        d.text((M, y), "⚠ Lỗi đọc Todoist", font=F(34), fill=MID)
    elif not tasks:
        d.text((M, y), "Không có việc hôm nay, ngày mai", font=F(34), fill=MID)
    else:
        shown = 0
        for t in tasks:
            if y + 46 > claude_top - 50:
                break
            d.rounded_rectangle([M, y + 6, M + 32, y + 38], radius=6, outline=BLACK, width=3)
            fnt = F(34, "SemiBold") if t["overdue"] or t["due"] == today else F(34)
            d.text((M + 52, y), fit(d, t["title"], fnt, 840), font=fnt, fill=BLACK)
            lbl = due_label(t["due"], today)
            d.text((W - M, y + 4), lbl, font=F(28, "Bold" if t["overdue"] else "Regular"),
                   fill=BLACK if t["overdue"] else MID, anchor="ra")
            y += 50
            shown += 1
        if len(tasks) > shown:
            d.text((M + 52, y), f"+{len(tasks) - shown} việc khác", font=F(26), fill=MID)

    # ----- Claude (gọn, chỉ khi PC đang mở) -----
    y = claude_top
    if show_claude:
        d.line([M, y, W - M, y], fill=BLACK, width=3)
        y += 16
        d.text((M, y), "Claude", font=F(26, "Bold"), fill=BLACK)
        d.text((W - M, y + 2), f"cập nhật {hm(c['updated'])}", font=F(22), fill=MID, anchor="ra")
        y += 42
        half = (W - 2 * M - 40) // 2
        for i, b in enumerate(c["bars"]):
            x = M + (i % 2) * (half + 40)
            yy = y + (i // 2) * 52
            d.text((x, yy), fit(d, b["name"], F(24, "SemiBold"), 130), font=F(24, "SemiBold"), fill=BLACK)
            bar(d, x + 140, yy + 6, half - 230, 20, b["pct"], c["pace"] if b["key"] == "seven_day" else None)
            d.text((x + half, yy - 2), f"{b['pct']}%", font=F(28, "Bold"), fill=BLACK, anchor="ra")
        y += 110

    # ----- Thời tiết 3 ngày -----
    d.line([M, y, W - M, y], fill=BLACK, width=2)
    if wx:
        fw3 = (W - 2 * M) // 3
        for i, f in enumerate(wx["forecast"]):
            x = M + i * fw3
            name = "Hôm nay" if f["date"] == today else THU[f["date"].weekday()]
            d.text((x, y + 14), name, font=F(24, "Bold"), fill=BLACK)
            d.text((x, y + 46), f"{f['lo']}°–{f['hi']}° · mưa {f['rain']}%", font=F(24), fill=DARK)
    d.text((W - M, H - 22), f"Biên Hòa · làm mới 15 phút · {hm(now)}", font=F(20), fill=MID, anchor="rd")
    return to_png(img)


def render_night(ctx):
    """Màn hình nghỉ đêm. Trước 0h: hiện NGÀY MAI. Sau 0h: hiện HÔM NAY (vì đã sang ngày mới)."""
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    now = ctx["now"]
    after_midnight = now.hour < 12
    tgt = now.date() if after_midnight else now.date() + timedelta(days=1)
    ld, lm, ly, _ = solar_to_lunar(tgt.day, tgt.month, tgt.year)
    clock.NIGHT.draw_colon(d)   # Kindle tự vẽ giờ:phút to ở giữa
    y = clock.NIGHT.bottom + 50
    lbl = ("HÔM NAY" if after_midnight else "NGÀY MAI") + f" · {THU[tgt.weekday()]}"
    d.text((W // 2, y), lbl, font=F(40, "SemiBold"), fill=DARK, anchor="ma")
    d.text((W // 2, y + 56), f"{tgt:%d/%m/%Y}", font=F(76, "Bold"), fill=BLACK, anchor="ma")
    d.text((W // 2, y + 152), f"Âm lịch {ld}/{lm} · ngày {can_chi_ngay(tgt.day, tgt.month, tgt.year)} · tháng {can_chi_thang(lm, ly)}",
           font=F(32), fill=DARK, anchor="ma")
    sh = ctx.get("shift_today") if after_midnight else ctx.get("shift_tomorrow")
    txt = shift_text(sh) or "Chưa có ca"
    fb = F(44, "Bold")
    tw = d.textlength(txt, font=fb)
    d.rounded_rectangle([W // 2 - tw // 2 - 32, y + 214, W // 2 + tw // 2 + 32, y + 292], radius=16, fill=BLACK)
    d.text((W // 2, y + 226), txt, font=fb, fill=255, anchor="ma")

    y += 340
    d.text((M, y), "VIỆC " + ("HÔM NAY" if after_midnight else "NGÀY MAI"), font=F(34, "Bold"), fill=BLACK)
    d.line([M, y + 50, W - M, y + 50], fill=BLACK, width=3)
    y += 72
    tasks = ctx.get("tasks")
    lst = [t for t in (tasks or []) if t["due"] == tgt or (after_midnight and t["due"] < tgt)]
    if tasks is None:
        d.text((M, y), "⚠ Lỗi đọc Todoist", font=F(36), fill=MID)
    elif not lst:
        d.text((M, y), "Chưa có việc nào", font=F(36), fill=MID)
    limit_y = H - 190
    for i, t in enumerate(lst):
        if y + 56 > limit_y:
            d.text((M + 70, y), f"+{len(lst) - i} việc khác", font=F(30), fill=MID)
            break
        fnt = F(40, "Bold") if i == 0 else F(38)
        d.text((M, y), f"{i + 1}.", font=fnt, fill=BLACK)
        d.text((M + 70, y), fit(d, t["title"], fnt, W - 2 * M - 70), font=fnt, fill=BLACK)
        y += 62

    tet = tet_countdown(tgt)
    if tet:
        d.text((W // 2, H - 130), tet, font=F(30), fill=DARK, anchor="ma")
    d.text((W // 2, H - 70), f"Chế độ đêm · bật lại lúc 4:30 · {hm(now)}", font=F(24), fill=MID, anchor="ma")
    return to_png(img)
