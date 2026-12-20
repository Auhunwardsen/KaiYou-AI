"""Small original line symbols for native navigation, rasterized once at display size."""
from functools import lru_cache


@lru_cache(maxsize=64)
def _raster(key, color, size):
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (144,144))
    d = ImageDraw.Draw(img)
    def stroke(*coords):
        xy = [(x*6,y*6) for x,y in zip(coords[::2],coords[1::2])]
        d.line(xy, fill=color, width=11, joint="curve")
        for x,y in (xy[0],xy[-1]):
            d.ellipse((x-5,y-5,x+5,y+5),fill=color)
    def box(x,y,w,h):
        d.rounded_rectangle((x*6,y*6,(x+w)*6,(y+h)*6),radius=10,outline=color,width=11)
    if key == "center":
        for x,y,w,h in [(2,3,9,7),(13,3,9,11),(2,12,9,9),(13,16,9,5)]:
            box(x,y,w,h)
    elif key == "project":
        box(3,3,18,18)
        stroke(7,9,9,11,13,7)
        stroke(7,16,17,16)
        stroke(16,9,17,9)
    elif key == "chat":
        stroke(7,17,3,21,3,5,5,3,19,3,21,5,21,15,19,17,7,17)
        stroke(8,8,16,8)
        stroke(8,12,13,12)
    elif key == "fl":
        for x,h in [(3,3),(7.5,7),(12,10),(16.5,5),(21,2)]:
            stroke(x,12-h,x,12+h)
    elif key == "editor":
        box(2,4,20,16)
        stroke(9,8,15,12,9,16,9,8)
    elif key == "skins":
        stroke(12,2,21,7,21,17,12,22,3,17,3,7,12,2)
        stroke(3,7,12,12,21,7)
        stroke(12,12,12,22)
    elif key == "library":
        stroke(12,6,7,4,2,4,2,18,7,18,12,20,17,18,22,18,22,4,17,4,12,6,12,20)
    elif key == "controls":
        for y,x in [(5,8),(12,16),(19,9)]:
            stroke(3,y,x-2,y)
            stroke(x+2,y,21,y)
            box(x-2,y-2,4,4)
    elif key == "activity":
        stroke(2,12,6,12,10,3,14,21,18,12,22,12)
    else:
        import math
        for r in (4,8):
            d.ellipse(((12-r)*6,(12-r)*6,(12+r)*6,(12+r)*6),outline=color,width=10)
        for i in range(8):
            a=math.pi*i/4
            stroke(*(v for r in (8,10) for v in (12+r*math.cos(a),12+r*math.sin(a))))
    return img.resize((size,size), Image.Resampling.LANCZOS)


def symbol(master, key, color, size=21):
    try:
        from PIL import ImageTk
        return ImageTk.PhotoImage(_raster(key, color, size), master=master)
    except (ImportError, AttributeError):
        return None
