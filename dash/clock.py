"""Đồng hồ do Kindle tự vẽ mỗi phút. Vị trí ở đây phải khớp với run.sh.
DAY: góc trên phải (thay chỗ nhiệt độ).  NIGHT: to, chính giữa phía trên."""
from PIL import Image, ImageDraw, ImageFont
import os

W, M = 1236, 56
_FONT = os.path.join(os.path.dirname(__file__), "fonts", "Inter-Bold.otf")


class Clock:
    def __init__(self, size, top, align):
        self.font = f = ImageFont.truetype(_FONT, size)
        d = ImageDraw.Draw(Image.new("L", (1, 1)))
        self.cw = int(max(d.textlength(str(i), font=f) for i in range(10))) + 2
        self.colw = int(d.textlength(":", font=f)) + size // 20
        bb = [d.textbbox((0, 0), str(i), font=f, anchor="ls") for i in range(10)]
        self.asc = -min(b[1] for b in bb) + 2
        self.ch = self.asc + max(b[3] for b in bb) + 2
        total = 4 * self.cw + self.colw
        x0 = W - M - total if align == "right" else (W - total) // 2
        self.top, self.x0 = top, x0
        self.xs = [x0, x0 + self.cw, x0 + 2 * self.cw + self.colw, x0 + 3 * self.cw + self.colw]
        self.bottom = top + self.ch

    def draw_colon(self, d):
        d.text((self.x0 + 2 * self.cw + self.colw // 2, self.top + self.asc - self.ch // 25), ":",
               font=self.font, fill=0, anchor="ms")

    def digit_png(self, i):
        im = Image.new("L", (self.cw, self.ch), 255)
        ImageDraw.Draw(im).text((self.cw // 2, self.asc), str(i), font=self.font, fill=0, anchor="ms")
        return im


DAY = Clock(120, 50, "right")
NIGHT = Clock(260, 110, "center")
