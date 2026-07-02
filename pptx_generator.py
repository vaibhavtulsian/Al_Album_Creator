"""
pptx_generator.py — v5: TROVE clean-fill renderer + self-arrange mode.

- No mat frame: photos FILL their slots cleanly (saliency-aware crop, which is
  small because a slot is only used when the aspect already fits well).
- TROVE house style: cream page, serif rust titles, grey kicker/body.
- Two render modes per page: 'trove' (use template slots+caption) and 'self'
  (use the fallback self-layout when no template fit).
"""
import io
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from PIL import Image, ImageFilter
import numpy as np

from layout_scorer import choose_layout

PAGE_IN = 8.25
CREAM=(244,240,230); PANEL=(240,233,221); RUST=(176,86,45)
INK=(60,54,44); GREY=(140,130,116)
TITLE_FONT="Georgia"; BODY_FONT="Arial"


def _rgb(t): return RGBColor(*t)
def _bg(slide,rgb): slide.background.fill.solid(); slide.background.fill.fore_color.rgb=_rgb(rgb)

def _sal_center(img):
    g=img.convert("L").resize((128,128))
    e=g.filter(ImageFilter.FIND_EDGES).filter(ImageFilter.GaussianBlur(3))
    a=np.asarray(e,dtype=np.float32)
    if a.sum()<1e-6: return .5,.5
    ys,xs=np.mgrid[0:128,0:128]
    return .5*float((a*xs).sum()/a.sum())/127+.25, .5*float((a*ys).sum()/a.sum())/127+.25

# Cropping has been removed per user request

def _photo(slide,path,rect):
    x,y,w,h=rect
    if w<=0 or h<=0: return
    try: im=Image.open(path).convert("RGB")
    except Exception: return
    
    # Fit photo proportionally without cropping
    im_w, im_h = im.size
    im_ratio = im_w / float(im_h)
    slot_ratio = float(w) / float(h)
    
    if im_ratio > slot_ratio:
        new_w = w
        new_h = w / im_ratio
    else:
        new_h = h
        new_w = h * im_ratio
        
    x_offset = x + (w - new_w) / 2.0
    y_offset = y + (h - new_h) / 2.0
    
    buf=io.BytesIO(); im.save(buf,"JPEG",quality=90); buf.seek(0)
    slide.shapes.add_picture(buf,Inches(x_offset*PAGE_IN),Inches(y_offset*PAGE_IN),Inches(new_w*PAGE_IN),Inches(new_h*PAGE_IN))

def _panel(slide,rect,fill=PANEL):
    x,y,w,h=rect
    sh=slide.shapes.add_shape(MSO_SHAPE.RECTANGLE,Inches(x*PAGE_IN),Inches(y*PAGE_IN),Inches(w*PAGE_IN),Inches(h*PAGE_IN))
    sh.fill.solid(); sh.fill.fore_color.rgb=_rgb(fill); sh.line.fill.background(); sh.shadow.inherit=False

def _txt(slide,rect,title,subtitle,kicker,*,align=PP_ALIGN.LEFT,title_pt=24):
    x,y,w,h=rect
    longest=max((len(t) for t in title.split()),default=1)
    title_pt=min(title_pt,max(13,int((w*PAGE_IN-0.2)*116/max(1,longest))))
    tb=slide.shapes.add_textbox(Inches(x*PAGE_IN),Inches(y*PAGE_IN),Inches(max(0.6,w*PAGE_IN)),Inches(max(0.4,h*PAGE_IN)))
    tf=tb.text_frame; tf.word_wrap=True; tf.vertical_anchor=MSO_ANCHOR.TOP; tf.margin_top=0; tf.margin_bottom=0
    first=True
    if kicker:
        p=tf.paragraphs[0]; first=False; p.alignment=align
        r=p.add_run(); r.text=kicker.upper(); r.font.name=BODY_FONT; r.font.size=Pt(9); r.font.color.rgb=_rgb(GREY)
    p=tf.paragraphs[0] if first else tf.add_paragraph(); p.alignment=align
    r=p.add_run(); r.text=title; r.font.name=TITLE_FONT; r.font.size=Pt(title_pt); r.font.color.rgb=_rgb(RUST)
    if subtitle:
        p2=tf.add_paragraph(); p2.alignment=align
        r2=p2.add_run(); r2.text=subtitle; r2.font.name=BODY_FONT; r2.font.size=Pt(11); r2.font.color.rgb=_rgb(INK)

def _caption(slide, cap, title, subtitle, kicker, multiphoto):
    style=cap["style"]; cr=cap["rect"]
    if style in ("panel","overlay_card"):
        _panel(slide,(cr[0]-0.01,cr[1]-0.01,cr[2]+0.02,cr[3]+0.02))
        _txt(slide,(cr[0]+0.02,cr[1]+0.02,cr[2]-0.04,cr[3]-0.02),title,subtitle,kicker,
             align=PP_ALIGN.CENTER if multiphoto else PP_ALIGN.LEFT)
    else:  # kicker / margin / side
        _txt(slide,cr,title,subtitle,kicker if style in ("kicker","side") else None,
             title_pt=22 if style=="side" else 24)


def generate_pptx_album(album_pages, output_path, album_title, album_subtitle,
                        album_date, gemini_tiebreak=None):
    prs=Presentation(); prs.slide_width=Inches(PAGE_IN); prs.slide_height=Inches(PAGE_IN)
    blank=prs.slide_layouts[6]
    ts=prs.slides.add_slide(blank); _bg(ts,CREAM)
    _txt(ts,(0.12,0.36,0.76,0.25),album_title,f"{album_subtitle}   |   {album_date}",
         "TRIPPAL / TROVE",align=PP_ALIGN.CENTER,title_pt=40)
    recent=[]
    for page in album_pages:
        slide=prs.slides.add_slide(blank); _bg(slide,CREAM)
        photos=page["photos"]
        for ph in photos:
            if "ar" not in ph:
                try:
                    with Image.open(ph["display_path"]) as im: ph["ar"]=im.width/im.height
                except Exception: ph["ar"]=1.0
        cap=page.get("page_caption",{}) or {}
        title=cap.get("title","Untitled"); subtitle=cap.get("subtitle","")
        kicker=(page.get("location","") or cap.get("kicker","")).strip()
        choice=page.get("layout_choice") or choose_layout(photos,recent=recent,
                gemini_tiebreak=gemini_tiebreak,caption_text=subtitle)

        if choice["mode"]=="trove":
            t=choice["template"]; assign=choice["assignment"]
            for si,slot in enumerate(t["slots"]):
                if si<len(assign) and assign[si] is not None:
                    _photo(slide,photos[assign[si]]["display_path"],slot)
            _caption(slide,t["caption"],title,subtitle,kicker,t["count"]>1)
            recent.append({"id":t["id"],"cap_style":t["caption"]["style"]})
        else:
            sl=choice["selflayout"]; assign=choice["assignment"]
            for si,slot in enumerate(sl["slots"]):
                if si<len(assign): _photo(slide,photos[assign[si]]["display_path"],slot)
            _caption(slide,sl["caption"],title,subtitle,kicker,len(sl["slots"])>1)
            recent.append({"id":"self","cap_style":sl["caption"]["style"]})
    prs.save(output_path)
    return output_path
