"""Extract exact slot + caption rectangles from the TROVE pptx, using the known
frame-count per template (from the deck labels) to separate photo slots from
caption cards."""
from pptx import Presentation
import json

prs = Presentation('trove.pptx')
W = prs.slide_width; H = prs.slide_height

# known frame counts from the deck's "/ N FRAMES" labels
COUNT = {}
for i in range(1,5):   COUNT[f"T{i:02d}"]=1
for i in range(5,11):  COUNT[f"T{i:02d}"]=2
for i in range(11,17): COUNT[f"T{i:02d}"]=3
for i in range(17,25): COUNT[f"T{i:02d}"]=4
for i in range(25,33): COUNT[f"T{i:02d}"]=5

def norm(sh): return (sh.left/W, sh.top/H, sh.width/W, sh.height/H)

def text_of(sh):
    t=""
    if sh.has_text_frame: t+=sh.text_frame.text
    if sh.shape_type==6:
        for c in sh.shapes: t+=text_of(c)
    return t

def is_line(x,y,w,h,eps=0.012): return w<eps or h<eps

out={}
for idx in range(1,len(prs.slides)):
    s=prs.slides[idx]; tid=f"T{idx:02d}"; want=COUNT[tid]
    groups=[]; captions=[]
    for sh in s.shapes:
        x,y,w,h=norm(sh)
        if is_line(x,y,w,h): continue
        if y>0.95 and h<0.05: continue  # footer
        txt=text_of(sh).strip(); area=w*h
        if txt:
            captions.append((area,(x,y,w,h),txt))
        elif sh.shape_type==6 and area>0.015:
            groups.append((area,(x,y,w,h)))
    # dedup overlapping mat/photo pairs -> keep outer (larger)
    groups.sort(key=lambda t:-t[0]); uniq=[]
    for area,rect in groups:
        x,y,w,h=rect; dup=False
        for (ux,uy,uw,uh) in uniq:
            if abs(x-ux)<0.035 and abs(y-uy)<0.035 and abs(w-uw)<0.06 and abs(h-uh)<0.06:
                dup=True;break
        if not dup: uniq.append(rect)
    # the photo slots are the `want` largest unique groups; remaining big group(s)
    # are caption cards. Take top `want` by area, then reading-order sort.
    uniq.sort(key=lambda r:-(r[2]*r[3]))
    slots=uniq[:want]
    leftover_cards=uniq[want:]   # caption panels, if any
    slots.sort(key=lambda r:(round(r[1],2),round(r[0],2)))
    # caption rect: prefer a leftover card that overlaps/has nearby text; else
    # the largest text block's bbox.
    cap_rect=None; cap_style="kicker"
    if leftover_cards:
        cap_rect=max(leftover_cards,key=lambda r:r[2]*r[3]); cap_style="panel"
    if captions:
        captions.sort(key=lambda t:-t[0])
        big=captions[0][1]
        if cap_rect is None:
            cap_rect=big
    out[tid]={"count":want,
              "slots":[[round(v,4) for v in r] for r in slots],
              "caption_rect":[round(v,4) for v in cap_rect] if cap_rect else None,
              "caption_style":cap_style}

json.dump(out,open('trove_geometry.json','w'),indent=1)
from collections import Counter
print("counts:",Counter(v["count"] for v in out.values()))
ok=all(len(v["slots"])==v["count"] for v in out.values())
print("all slot counts match frame counts:", ok)
for tid in ["T01","T05","T08","T12","T20","T32"]:
    print(tid,out[tid]["slots"], "cap:",out[tid]["caption_rect"], out[tid]["caption_style"])
