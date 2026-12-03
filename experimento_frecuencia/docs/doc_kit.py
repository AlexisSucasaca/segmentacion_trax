"""Kit comun para generar los PPT (python-pptx) y Word (python-docx) de los analisis de segmentacion.

Estilo: azul marino dominante (segmentacion = valor del cliente), dorado como acento, titulos Cambria, texto Calibri.
"""
import io
import pathlib
import subprocess

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from docx import Document  # noqa: E402
from docx.enum.table import WD_TABLE_ALIGNMENT  # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH  # noqa: E402
from docx.oxml import OxmlElement  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402
from docx.shared import Cm, Pt, RGBColor as DRGB  # noqa: E402
from pptx import Presentation  # noqa: E402
from pptx.chart.data import CategoryChartData  # noqa: E402
from pptx.dml.color import RGBColor  # noqa: E402
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION  # noqa: E402
from pptx.enum.shapes import MSO_SHAPE  # noqa: E402
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN  # noqa: E402
from pptx.util import Inches, Pt as PPt  # noqa: E402

NAVY, GOLD, SLATE, TEAL = "1F2A44", "B8860B", "5B6B82", "2A7F8E"
LIGHT, LINE, MUTED, WHITE, RED, GREEN = "EEF1F6", "D5DBE5", "5F6B7A", "FFFFFF", "A23B2A", "2E7D4F"
SERIES = [NAVY, GOLD, TEAL, "9AA3AF"]
HEAD, BODY = "Cambria", "Calibri"
MILES = '[>=1000]#\\.##0;0'  # miles con punto, sin depender del Windows del lector
W, H = 13.333, 7.5


def rgb(h):
    return RGBColor.from_string(h)


# ======================================================================= PPT
class Deck:
    def __init__(self, footer):
        self.p = Presentation()
        self.p.slide_width, self.p.slide_height = Inches(W), Inches(H)
        self.blank = self.p.slide_layouts[6]
        self.footer = footer
        self.n = 0

    # ---------- primitives
    def text(self, s, x, y, w, h, runs, size=16, color=NAVY, bold=False, font=BODY, align=PP_ALIGN.LEFT,
             anchor=MSO_ANCHOR.TOP, italic=False, name=None):
        """runs: str | list of paragraphs; each paragraph str | list[(text, {opts})]."""
        tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        if name:
            tb.name = name
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        tf.vertical_anchor = anchor
        paras = runs if isinstance(runs, list) else [runs]
        for i, para in enumerate(paras):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = align
            parts = para if isinstance(para, list) else [(para, {})]
            for t, o in parts:
                r = p.add_run()
                r.text = t
                f = r.font
                f.name = o.get("font", font)
                f.size = PPt(o.get("size", size))
                f.bold = o.get("bold", bold)
                f.italic = o.get("italic", italic)
                f.color.rgb = rgb(o.get("color", color))
            if i < len(paras) - 1:
                p.space_after = PPt(6)
        return tb

    def bullets(self, s, x, y, w, h, items, size=16, color=NAVY, gap=8):
        """items: list of str | (str, level) | list-of-runs."""
        tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        for i, it in enumerate(items):
            lvl = 0
            if isinstance(it, tuple):
                it, lvl = it
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            parts = it if isinstance(it, list) else [(it, {})]
            for t, o in parts:
                r = p.add_run()
                r.text = t
                r.font.name = BODY
                r.font.size = PPt(o.get("size", size - 2 * lvl))
                r.font.bold = o.get("bold", False)
                r.font.color.rgb = rgb(o.get("color", color))
            pPr = p._p.get_or_add_pPr()
            ind = 0.28 + 0.3 * lvl
            pPr.set("marL", str(int(Inches(ind))))
            pPr.set("indent", str(int(-Inches(0.24))))
            for tag in ("a:buNone", "a:buChar", "a:buAutoNum"):
                for e in pPr.findall(qn(tag)):
                    pPr.remove(e)
            bc = OxmlElement("a:buClr")
            sc = OxmlElement("a:srgbClr")
            sc.set("val", GOLD)
            bc.append(sc)
            pPr.append(bc)
            bu = OxmlElement("a:buChar")
            bu.set("char", "•" if lvl == 0 else "–")
            pPr.append(bu)
            p.space_after = PPt(gap)
        return tb

    def box(self, s, x, y, w, h, fill=LIGHT, line=None, rounded=True, name=None):
        shp = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE,
                                 Inches(x), Inches(y), Inches(w), Inches(h))
        if rounded:
            shp.adjustments[0] = 0.08
        shp.fill.solid()
        shp.fill.fore_color.rgb = rgb(fill)
        if line:
            shp.line.color.rgb = rgb(line)
            shp.line.width = PPt(1)
        else:
            shp.line.fill.background()
        shp.shadow.inherit = False
        if name:
            shp.name = name
        return shp

    def circle_num(self, s, x, y, d, label, fill=GOLD, color=WHITE, size=16):
        c = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(d), Inches(d))
        c.fill.solid()
        c.fill.fore_color.rgb = rgb(fill)
        c.line.fill.background()
        c.shadow.inherit = False
        tf = c.text_frame
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        r = p.add_run()
        r.text = str(label)
        r.font.size, r.font.bold, r.font.name = PPt(size), True, BODY
        r.font.color.rgb = rgb(color)
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        return c

    # ---------- slide frames
    def _chrome(self, s, dark=False, source=None):
        self.n += 1
        col = "AEB8C8" if dark else MUTED
        self.text(s, 0.6, H - 0.42, 9.5, 0.3, source or self.footer, size=10, color=col)
        self.text(s, W - 1.1, H - 0.42, 0.5, 0.3, str(self.n), size=10, color=col, align=PP_ALIGN.RIGHT)

    def title_slide(self, title, subtitle, meta):
        s = self.p.slides.add_slide(self.blank)
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = rgb(NAVY)
        self.circle_num(s, 0.8, 1.2, 0.5, "", fill=GOLD)
        self.text(s, 0.8, 2.0, 11.5, 2.2, title, size=40, color=WHITE, bold=True, font=HEAD, anchor=MSO_ANCHOR.BOTTOM)
        self.text(s, 0.8, 4.4, 11.0, 1.2, subtitle, size=20, color="D9DEE7")
        self.text(s, 0.8, 6.3, 11.0, 0.5, meta, size=12, color="AEB8C8")
        self.n += 1
        return s

    def section(self, title, lead):
        s = self.p.slides.add_slide(self.blank)
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = rgb(NAVY)
        self.text(s, 0.8, 2.6, 11.5, 1.2, title, size=36, color=WHITE, bold=True, font=HEAD, anchor=MSO_ANCHOR.BOTTOM)
        self.text(s, 0.8, 4.0, 11.0, 1.4, lead, size=18, color="D9DEE7")
        self._chrome(s, dark=True)
        return s

    def content(self, title, source=None, kicker=None):
        s = self.p.slides.add_slide(self.blank)
        if kicker:
            self.text(s, 0.6, 0.32, 12, 0.3, kicker.upper(), size=11, color=GOLD, bold=True)
        self.text(s, 0.6, 0.6, 12.1, 0.95, title, size=28, bold=True, font=HEAD, anchor=MSO_ANCHOR.TOP)
        self._chrome(s, source=source)
        return s

    def notes(self, s, txt):
        s.notes_slide.notes_text_frame.text = txt

    # ---------- composites
    def stat(self, s, x, y, w, h, big, label, sub=None, fill=LIGHT, big_color=NAVY):
        self.box(s, x, y, w, h, fill=fill)
        self.text(s, x + 0.25, y + 0.2, w - 0.5, 0.9, big, size=36, bold=True, color=big_color, font=HEAD)
        self.text(s, x + 0.25, y + 1.1, w - 0.5, 0.6, label, size=14, bold=True, color=NAVY)
        if sub:
            self.text(s, x + 0.25, y + 1.6, w - 0.5, h - 1.7, sub, size=12, color=MUTED)

    def table(self, s, x, y, w, rows, col_w=None, size=12, header_fill=NAVY, row_h=0.36, bold_last=False,
              highlight_rows=(), align_first_left=True, cell_fill=None):
        nr, nc = len(rows), len(rows[0])
        gt = s.shapes.add_table(nr, nc, Inches(x), Inches(y), Inches(w), Inches(row_h * nr))
        t = gt.table
        tblPr = t._tbl.tblPr
        for e in tblPr.findall(qn("a:tableStyleId")):
            tblPr.remove(e)
        col_w = col_w or [w / nc] * nc
        for j, cw in enumerate(col_w):
            t.columns[j].width = Inches(cw)
        for i in range(nr):
            t.rows[i].height = Inches(row_h)
            for j in range(nc):
                c = t.cell(i, j)
                c.margin_left = c.margin_right = Inches(0.08)
                c.margin_top = c.margin_bottom = Inches(0.03)
                c.vertical_anchor = MSO_ANCHOR.MIDDLE
                tf = c.text_frame
                tf.word_wrap = True
                p = tf.paragraphs[0]
                largo = any(len(str(rows[k][j])) > 28 for k in range(1, nr))
                p.alignment = PP_ALIGN.LEFT if ((j == 0 and align_first_left) or largo) else PP_ALIGN.CENTER
                r = p.add_run()
                r.text = str(rows[i][j])
                r.font.name, r.font.size = BODY, PPt(size)
                hdr = i == 0
                r.font.bold = hdr or (bold_last and i == nr - 1) or (i in highlight_rows)
                r.font.color.rgb = rgb(WHITE if hdr else NAVY)
                c.fill.solid()
                fill = header_fill if hdr else ("FBF3DC" if i in highlight_rows else (WHITE if i % 2 else LIGHT))
                if cell_fill and not hdr:
                    fill = cell_fill(i, j) or fill
                c.fill.fore_color.rgb = rgb(fill)
        return gt

    def _style_chart(self, ch, legend=True, size=12, num_fmt=None, labels=True, label_fmt=None, gridlines=True):
        ch.font.size = PPt(size)
        ch.font.name = BODY
        ch.font.color.rgb = rgb(MUTED)
        ch.has_legend = legend
        if legend:
            ch.legend.position = XL_LEGEND_POSITION.TOP
            ch.legend.include_in_layout = False
            ch.legend.font.size = PPt(size)
        try:
            va = ch.value_axis
            va.has_major_gridlines = gridlines
            if gridlines:
                va.major_gridlines.format.line.color.rgb = rgb(LINE)
            va.format.line.fill.background()
            if num_fmt:
                va.tick_labels.number_format = num_fmt
                va.tick_labels.number_format_is_linked = False
            ca = ch.category_axis
            ca.format.line.color.rgb = rgb(LINE)
            ca.has_major_gridlines = False
        except Exception:
            pass
        if labels:
            pl = ch.plots[0]
            pl.has_data_labels = True
            dl = pl.data_labels
            dl.font.size = PPt(size - 1)
            dl.font.color.rgb = rgb(NAVY)
            if label_fmt:
                dl.number_format = label_fmt
                dl.number_format_is_linked = False

    @staticmethod
    def point_labels(ch, series, fmt, color=NAVY, size=11, position=None):
        """Etiquetas de datos escritas como texto (formato peruano, independiente del Windows del lector)."""
        for ser, (_, vals) in zip(ch.plots[0].series, series):
            for j, v in enumerate(vals):
                txt = fmt(v) if v is not None else ""
                dl = ser.points[j].data_label
                if not txt:
                    dl.has_text_frame = True
                    dl.text_frame.text = ""
                    continue
                dl.has_text_frame = True
                dl.text_frame.text = txt
                r = dl.text_frame.paragraphs[0].runs[0]
                r.font.size, r.font.name = PPt(size), BODY
                r.font.color.rgb = rgb(color)
                if position is not None:
                    dl.position = position

    def bar(self, s, x, y, w, h, cats, series, colors=None, horizontal=False, stacked=False, num_fmt=None,
            label_fmt=None, legend=None, gap=60, labels=True, title=None, overlap=None, fmt=None, hide_axis=None):
        cd = CategoryChartData()
        cd.categories = cats
        for name, vals in series:
            cd.add_series(name, vals)
        if horizontal:
            kind = XL_CHART_TYPE.BAR_STACKED if stacked else XL_CHART_TYPE.BAR_CLUSTERED
        else:
            kind = XL_CHART_TYPE.COLUMN_STACKED if stacked else XL_CHART_TYPE.COLUMN_CLUSTERED
        gf = s.shapes.add_chart(kind, Inches(x), Inches(y), Inches(w), Inches(h), cd)
        ch = gf.chart
        legend = (len(series) > 1) if legend is None else legend
        self._style_chart(ch, legend=legend, num_fmt=num_fmt, labels=labels, label_fmt=label_fmt)
        if title:
            ch.has_title = True
            ch.chart_title.text_frame.text = title
            tp = ch.chart_title.text_frame.paragraphs[0]
            tp.runs[0].font.size = PPt(13)
            tp.runs[0].font.bold = True
            tp.runs[0].font.color.rgb = rgb(NAVY)
        else:
            ch.has_title = False
        pl = ch.plots[0]
        pl.gap_width = gap
        if overlap is not None:
            pl.overlap = overlap
        elif stacked:
            pl.overlap = 100
        colors = colors or SERIES
        for i, ser in enumerate(pl.series):
            ser.format.fill.solid()
            ser.format.fill.fore_color.rgb = rgb(colors[i % len(colors)])
            ser.invert_if_negative = False
        if labels and stacked:
            pl.data_labels.position = XL_LABEL_POSITION.CENTER
            pl.data_labels.font.color.rgb = rgb(WHITE)
        elif labels:
            pl.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
        if fmt:
            self.point_labels(ch, series, fmt, color=WHITE if stacked else NAVY,
                              position=XL_LABEL_POSITION.CENTER if stacked else XL_LABEL_POSITION.OUTSIDE_END)
        if hide_axis if hide_axis is not None else bool(fmt):
            ch.value_axis.visible = False
            ch.value_axis.has_major_gridlines = False
        return ch

    def line(self, s, x, y, w, h, cats, series, colors=None, num_fmt=None, legend=None, labels=False,
             label_fmt=None, title=None, widths=None, dashes=None):
        cd = CategoryChartData()
        cd.categories = cats
        for name, vals in series:
            cd.add_series(name, vals)
        gf = s.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, Inches(x), Inches(y), Inches(w), Inches(h), cd)
        ch = gf.chart
        legend = (len(series) > 1) if legend is None else legend
        self._style_chart(ch, legend=legend, num_fmt=num_fmt, labels=labels, label_fmt=label_fmt)
        if title:
            ch.has_title = True
            ch.chart_title.text_frame.text = title
            r = ch.chart_title.text_frame.paragraphs[0].runs[0]
            r.font.size, r.font.bold = PPt(13), True
            r.font.color.rgb = rgb(NAVY)
        else:
            ch.has_title = False
        colors = colors or SERIES
        from pptx.enum.chart import XL_MARKER_STYLE
        from pptx.enum.dml import MSO_LINE_DASH_STYLE
        for i, ser in enumerate(ch.plots[0].series):
            ser.smooth = False
            ser.format.line.color.rgb = rgb(colors[i % len(colors)])
            ser.format.line.width = PPt((widths or [2.25] * 10)[i])
            if dashes and dashes[i]:
                ser.format.line.dash_style = MSO_LINE_DASH_STYLE.DASH
            ser.marker.style = XL_MARKER_STYLE.CIRCLE
            ser.marker.size = 7
            ser.marker.format.fill.solid()
            ser.marker.format.fill.fore_color.rgb = rgb(colors[i % len(colors)])
            ser.marker.format.line.color.rgb = rgb(WHITE)
        return ch

    def save(self, path):
        self.p.save(path)


# ======================================================================= WORD
class Doc:
    def __init__(self, title, subtitle, meta):
        d = self.d = Document()
        sec = d.sections[0]
        sec.page_width, sec.page_height = Cm(21), Cm(29.7)
        sec.left_margin = sec.right_margin = Cm(2.3)
        sec.top_margin = sec.bottom_margin = Cm(2.2)
        st = d.styles
        st["Normal"].font.name = BODY
        st["Normal"].font.size = Pt(11)
        st["Normal"]._element.rPr.rFonts.set(qn("w:eastAsia"), BODY)
        st["Normal"].paragraph_format.space_after = Pt(6)
        st["Normal"].paragraph_format.line_spacing = 1.15
        for name, size, before, after in (("Title", 26, 0, 6), ("Heading 1", 18, 18, 6), ("Heading 2", 14, 12, 4),
                                          ("Heading 3", 12, 10, 3)):
            s = st[name]
            s.font.name, s.font.size, s.font.bold = HEAD, Pt(size), True
            s.font.color.rgb = DRGB.from_string(NAVY)
            rpr = s._element.get_or_add_rPr()
            rf = rpr.find(qn("w:rFonts"))
            if rf is None:
                rf = OxmlElement("w:rFonts")
                rpr.append(rf)
            for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
                rf.set(qn(a), HEAD)
            for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
                if rf.get(qn(a)) is not None:
                    del rf.attrib[qn(a)]
            s.paragraph_format.space_before, s.paragraph_format.space_after = Pt(before), Pt(after)
            s.paragraph_format.keep_with_next = True
        for name in ("List Bullet", "List Bullet 2", "List Number"):
            st[name].font.name, st[name].font.size = BODY, Pt(11)
            st[name].paragraph_format.space_after = Pt(3)
        d.add_paragraph(title, style="Title")
        p = d.add_paragraph()
        r = p.add_run(subtitle)
        r.font.size, r.font.color.rgb = Pt(13), DRGB.from_string(SLATE)
        p = d.add_paragraph()
        r = p.add_run(meta)
        r.font.size, r.font.color.rgb = Pt(10), DRGB.from_string(MUTED)
        # pie de pagina con numero
        fp = sec.footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r = fp.add_run()
        for t, txt in (("begin", None), (None, "PAGE"), ("end", None)):
            if t:
                e = OxmlElement("w:fldChar")
                e.set(qn("w:fldCharType"), t)
            else:
                e = OxmlElement("w:instrText")
                e.set(qn("xml:space"), "preserve")
                e.text = txt
            r._r.append(e)
        r.font.size = Pt(9)

    def h1(self, t):
        self.d.add_heading(t, level=1)

    def h2(self, t):
        self.d.add_heading(t, level=2)

    def h3(self, t):
        self.d.add_heading(t, level=3)

    def p(self, runs, size=None, italic=False, color=None, align=None):
        par = self.d.add_paragraph()
        parts = runs if isinstance(runs, list) else [(runs, {})]
        for t, o in parts:
            r = par.add_run(t)
            r.bold = o.get("bold", False)
            r.italic = o.get("italic", italic)
            if size:
                r.font.size = Pt(size)
            if o.get("color", color):
                r.font.color.rgb = DRGB.from_string(o.get("color", color))
        if align == "center":
            par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        return par

    def bullets(self, items, numbered=False):
        for it in items:
            lvl = 0
            if isinstance(it, tuple):
                it, lvl = it
            style = "List Number" if numbered else ("List Bullet 2" if lvl else "List Bullet")
            par = self.d.add_paragraph(style=style)
            parts = it if isinstance(it, list) else [(it, {})]
            for t, o in parts:
                r = par.add_run(t)
                r.bold = o.get("bold", False)

    def callout(self, title, text):
        t = self.d.add_table(rows=1, cols=1)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        c = t.cell(0, 0)
        self._shade(c, "FBF3DC")
        c.width = Cm(16.4)
        p = c.paragraphs[0]
        r = p.add_run(title)
        r.bold = True
        r.font.color.rgb = DRGB.from_string(NAVY)
        for line in (text if isinstance(text, list) else [text]):
            q = c.add_paragraph()
            parts = line if isinstance(line, list) else [(line, {})]
            for tx, o in parts:
                rr = q.add_run(tx)
                rr.bold = o.get("bold", False)
        self.d.add_paragraph()

    @staticmethod
    def _shade(cell, fill):
        tcPr = cell._tc.get_or_add_tcPr()
        sh = OxmlElement("w:shd")
        sh.set(qn("w:val"), "clear")
        sh.set(qn("w:color"), "auto")
        sh.set(qn("w:fill"), fill)
        tcPr.append(sh)

    def table(self, rows, widths_cm=None, size=9.5, bold_last=False, highlight_rows=(), caption=None):
        nr, nc = len(rows), len(rows[0])
        t = self.d.add_table(rows=nr, cols=nc)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.style = self.d.styles["Table Grid"]
        widths_cm = widths_cm or [16.4 / nc] * nc
        for i in range(nr):
            for j in range(nc):
                c = t.cell(i, j)
                c.width = Cm(widths_cm[j])
                p = c.paragraphs[0]
                p.paragraph_format.space_after = Pt(0)
                largo = any(len(str(rows[k][j])) > 28 for k in range(1, nr))
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT if (j == 0 or largo) else WD_ALIGN_PARAGRAPH.CENTER
                r = p.add_run(str(rows[i][j]))
                r.font.size = Pt(size)
                if i == 0:
                    r.bold = True
                    r.font.color.rgb = DRGB.from_string(WHITE)
                    self._shade(c, NAVY)
                else:
                    r.bold = (bold_last and i == nr - 1) or i in highlight_rows
                    if i in highlight_rows:
                        self._shade(c, "FBF3DC")
                    elif i % 2 == 0:
                        self._shade(c, LIGHT)
        if caption:
            cp = self.d.add_paragraph()
            r = cp.add_run(caption)
            r.italic, r.font.size = True, Pt(9)
            r.font.color.rgb = DRGB.from_string(MUTED)
        else:
            self.d.add_paragraph()

    def figure(self, fig, width_cm=16, caption=None):
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=200, bbox_inches="tight")
        plt.close(fig)
        buf.seek(0)
        self.d.add_picture(buf, width=Cm(width_cm))
        self.d.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        if caption:
            cp = self.d.add_paragraph()
            r = cp.add_run(caption)
            r.italic, r.font.size = True, Pt(9)
            r.font.color.rgb = DRGB.from_string(MUTED)

    def page_break(self):
        self.d.add_page_break()

    def save(self, path):
        z = self.d.settings.element.find(qn("w:zoom"))
        if z is not None and z.get(qn("w:percent")) is None:   # la plantilla de python-docx lo omite (schema lo exige)
            z.set(qn("w:percent"), "100")
        self.d.save(path)


def mpl_style():
    plt.rcParams.update({"font.family": "Calibri", "font.size": 10, "axes.edgecolor": "#" + LINE,
                         "axes.labelcolor": "#" + MUTED, "xtick.color": "#" + MUTED, "ytick.color": "#" + MUTED,
                         "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                         "grid.color": "#" + LINE, "grid.linewidth": 0.6, "axes.axisbelow": True,
                         "axes.titleweight": "bold", "axes.titlecolor": "#" + NAVY, "axes.titlesize": 11,
                         "legend.frameon": False})


def c(h):
    return "#" + h


# ======================================================================= render para QA (Office por COM)
def render(pptx_path=None, docx_path=None, outdir=None):
    """Exporta a PNG/PDF con PowerPoint/Word instalados (solo para revision visual)."""
    outdir = pathlib.Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    ps = []
    if pptx_path:
        ps.append(f"""
$pp = New-Object -ComObject PowerPoint.Application
$pr = $pp.Presentations.Open('{pathlib.Path(pptx_path).resolve()}', $true, $false, $false)
$i = 1; foreach ($s in $pr.Slides) {{ $s.Export('{outdir.resolve()}\\slide-' + $i.ToString('00') + '.png', 'PNG', 1600, 900); $i++ }}
$pr.Close(); $pp.Quit()""")
    if docx_path:
        pdf = outdir / (pathlib.Path(docx_path).stem + ".pdf")
        ps.append(f"""
$w = New-Object -ComObject Word.Application; $w.Visible = $false
$doc = $w.Documents.Open('{pathlib.Path(docx_path).resolve()}', $false, $true)
$doc.ExportAsFixedFormat('{pdf.resolve()}', 17); $doc.Close($false); $w.Quit()""")
    subprocess.run(["powershell", "-NoProfile", "-Command", "\n".join(ps)], check=True)
    if docx_path:
        import pymupdf
        with pymupdf.open(pdf) as doc:
            for i, pg in enumerate(doc, 1):
                pg.get_pixmap(dpi=70).save(str(outdir / f"page-{i:02d}.png"))
            return len(doc)
