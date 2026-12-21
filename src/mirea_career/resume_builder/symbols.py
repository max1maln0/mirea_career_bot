"""Small line icons shared by the PDF and the editable Word document."""

from functools import lru_cache
from io import BytesIO

from PIL import Image, ImageDraw


@lru_cache(maxsize=24)
def symbol(kind, ink, background=None):
    image = Image.new("RGBA", (144, 144))
    draw = ImageDraw.Draw(image)
    if background:
        draw.ellipse((0, 0, 143, 143), fill="#" + background)
    color = "#" + ink
    scale = 3.6 if background else 6

    def points(*coords):
        return tuple(round((i - 12) * scale + 72) for i in coords)

    def line(*coords):
        draw.line(points(*coords), color, round(scale * 1.7), joint="curve")

    def oval(*coords):
        draw.ellipse(points(*coords), outline=color, width=round(scale * 1.8))

    if kind == "city":
        oval(5, 2, 19, 16)
        oval(10, 7, 14, 11)
        line(6, 12, 12, 22, 18, 12)
    elif kind == "email":
        line(2, 5, 22, 5, 22, 19, 2, 19, 2, 5, 12, 13, 22, 5)
    elif kind == "phone":
        line(
            4,
            2,
            9,
            2,
            10,
            7,
            7,
            10,
            10,
            14,
            14,
            17,
            17,
            14,
            22,
            15,
            22,
            20,
            19,
            22,
            13,
            21,
            7,
            17,
            3,
            11,
            2,
            5,
            4,
            2,
        )
    elif kind == "telegram":
        line(2, 11, 22, 3, 18, 21, 10, 15, 17, 8, 8, 13, 2, 11)
    elif kind == "О себе":
        oval(8, 2, 16, 10)
        line(4, 21, 4, 18, 6, 15, 9, 14, 15, 14, 18, 15, 20, 18, 20, 21)
    elif kind == "Опыт и стажировки":
        line(8, 6, 8, 3, 16, 3, 16, 6)
        line(2, 6, 22, 6, 22, 20, 2, 20, 2, 6)
        line(2, 11, 12, 14, 22, 11)
        line(12, 12, 12, 16)
    elif kind == "Образование":
        line(1, 9, 12, 4, 23, 9, 12, 14, 1, 9)
        line(6, 12, 6, 17, 12, 20, 18, 17, 18, 12)
        line(22, 10, 22, 17)
    elif kind == "Курсы и сертификаты":
        oval(5, 2, 19, 16)
        line(8, 15, 6, 22, 12, 19, 18, 22, 16, 15)
    else:
        line(2, 5, 9, 5, 11, 8, 22, 8, 22, 20, 2, 20, 2, 5)
        line(2, 11, 22, 11)
    out = BytesIO()
    image.save(out, "PNG")
    return out.getvalue()
