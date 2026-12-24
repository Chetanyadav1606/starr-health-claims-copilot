"""Draws made-up claim documents as pictures, for the demo site and the change request evaluation."""
import pymupdf


def sheet(title, sub, rows, items=(), total=None, card=False) -> bytes:
    """One printed page, turned slightly and saved as a picture so that it really has to be read."""
    d = pymupdf.open(); p = d.new_page(width=520 if card else 595, height=300 if card else 700); y = 50
    if card:
        p.draw_rect((0, 0, 520, 62), fill=(.12, .3, .6), color=None)
    p.insert_text((42, y - (10 if card else 0)), title, fontsize=19, fontname="hebo", color=(1, 1, 1) if card else (.08, .13, .23)); y += 34
    if sub:
        p.insert_text((42, y), sub, fontsize=13, fontname="hebo"); y += 28
    for k, v in rows:
        p.insert_text((42, y), k, fontsize=11); p.insert_text((215, y), str(v), fontsize=11.5, fontname="hebo" if card else "helv"); y += 23
    if items:
        y += 12
        for i, (k, v) in enumerate([("Particulars", "Amount (Rs)"), *[(k, f"{v:,.2f}") for k, v in items], ("TOTAL", f"{total:,.2f}")]):
            f = "hebo" if i == 0 or k == "TOTAL" else "helv"
            p.insert_text((42, y), k, fontsize=11.5, fontname=f); p.insert_text((420, y), v, fontsize=11.5, fontname=f); p.draw_line((42, y + 7), (545, y + 7), color=(.8, .84, .9)); y += 24
    if not card:
        p.insert_text((42, 660), "MADE-UP DOCUMENT FOR A DEMONSTRATION", fontsize=9, color=(.6, .2, .25))
    pix = p.get_pixmap(dpi=150, colorspace=pymupdf.csRGB)
    return pix.tobytes("jpg", jpg_quality=88)
