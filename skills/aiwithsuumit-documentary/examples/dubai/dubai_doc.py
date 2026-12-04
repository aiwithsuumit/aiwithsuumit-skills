"""
"How a Pearl Village Became Dubai" - documentary made with the AI with Suumit Documentary skill.

    python dubai_doc.py stills        -> renders/dubai_stills.jpg  (check the layout)
    python dubai_doc.py part 0 20     -> quick test of the first 20 seconds
    python dubai_doc.py               -> renders/dubai_documentary.mp4

Narration: script/script.txt. If voiceover/voiceover.mp3 exists, scenes are timed to it
(run align.py first); otherwise timing is estimated at a normal narration pace.
"""
import json, os, sys

PROJ = os.path.dirname(os.path.abspath(__file__))
for p in (os.path.join(PROJ, "..", "AI with Suumit Skills", "aiwithsuumit-documentary", "scripts"),
          os.path.join(PROJ, "..", "..", "scripts"),                      # when inside the skill's examples/ folder
          os.path.expanduser("~/.claude/skills/aiwithsuumit-documentary/scripts")):
    if os.path.isdir(p):
        sys.path.insert(0, p)
        break
from docengine import *
from docaudio import Score

LINES = [l.strip() for l in open(os.path.join(PROJ, "script", "script.txt"), encoding="utf-8") if l.strip()]
VO = os.path.join(PROJ, "voiceover", "voiceover.mp3")
TIMING_FILE = os.path.join(PROJ, "voiceover", "timing.json")
TIMING = json.load(open(TIMING_FILE)) if os.path.exists(TIMING_FILE) else estimate_timing(LINES)
D = [tm["end"] - tm["start"] for tm in TIMING]          # how long each line is spoken

# places (lon, lat)
ABU_DHABI, DUBAI, LINGEH, MUMBAI, FATEH = (54.37, 24.47), (55.30, 25.26), (54.88, 26.56), (72.88, 19.08), (54.42, 25.58)
GULF = Cam(53.0, 25.2, 22)
UAE = Cam(54.75, 24.45, 6.4)
EMIRATES = ["ARE/Abu Dhabi", "ARE/Dubay", "ARE/Sharjah", "ARE/Ajman", "ARE/Umm Al Qaywayn", "ARE/Fujayrah"]


def counter_shot(img, c):
    """Custom style for this video: the population number counts up."""
    t = c["t"]
    img.paste(paper_texture(PAPER, 41, True))
    draw_text(img, (W * 0.27, H * 0.33), "1833", font("serif", 60, 700), RED, "mm", alpha=prog(t, 0.1))
    draw_text(img, (W * 0.27, H * 0.52), "800", font("serif", 170, 900), INK, "mm", alpha=prog(t, 0.2))
    draw_text(img, (W * 0.27, H * 0.66), "people", font("italic", 54, 500), INK, "mm", alpha=prog(t, 0.3))
    k = prog(t, 1.6, 1.8)
    if k > 0:
        n = int(lerp(800, 3_500_000, k ** 3))
        draw_text(img, (W * 0.5, H * 0.52), "→", font("serif", 120, 400), RED, "mm", alpha=k)
        draw_text(img, (W * 0.74, H * 0.33), "TODAY", font("serif", 60, 700), RED, "mm", alpha=k)
        draw_text(img, (W * 0.74, H * 0.52), f"{n:,}" + ("+" if k >= 1 else ""), font("serif", 150, 900), INK, "mm", alpha=k)
        draw_text(img, (W * 0.74, H * 0.66), "people", font("italic", 54, 500), INK, "mm", alpha=k)


def ending_shot(img, c):
    photo_shot(img, c, SKYLINE, zoom=(1.0, 1.1), focus=(0.5, 0.45))
    darken = prog(c["t"], c["dur"] - 3.2, 1.0)
    if darken > 0:
        img.paste(Image.blend(img, Image.new("RGB", img.size), darken * 0.6))
        draw_text(img, (W / 2, H * 0.45), "FROM PEARLS TO SKYSCRAPERS", font("serif", 84, 800), CREAM, "mm",
                  spacing=6 * U, alpha=darken, shadow=(0, 6, 12))
        draw_text(img, (W / 2, H * 0.57), "Made with Claude  ·  AI with Suumit Documentary skill",
                  font("italic", 40, 500), CREAM, "mm", alpha=prog(c["t"], c["dur"] - 2.4, 0.8))


# Real public-domain photos (see assets/photos/CREDITS.txt) + one drawn stand-in for the modern skyline.
PH = os.path.join(PROJ, "assets", "photos")
DIVER = load_photo(os.path.join(PH, "pearl_diver_1911.jpg"), gamma=1.6)
DIVERS = load_photo(os.path.join(PH, "pearl_divers_1908.jpg"))
SKYLINE = load_photo(illustration("skyline", seed=5), sepia=0.6)
RASHID = load_photo(os.path.join(PH, "sheikh_rashid_1971.jpg"))
RASHID = RASHID.crop((0, 0, RASHID.width, int(RASHID.width * 0.86)))   # keep the head and face in the polaroid
PORT_JA = load_photo(os.path.join(PH, "jebel_ali_port_2007.jpg"), bw=False)
PLANE = load_photo(os.path.join(PH, "emirates_a380_2019.jpg"), bw=False)
BURJ = load_photo(os.path.join(PH, "burj_khalifa_2022.jpg"), bw=False)
UAE_FLAG = dict(stripes=[(0, 115, 47), WHITE, BLACK], hoist=((239, 51, 64), 0.25))


def uae_oil_shot(img, c):
    """Map: oil found offshore (ships carry it away), then the emirates light up, then the UAE flag."""
    d = c["dur"]
    cam_a, cam_b = Cam(54.8, 24.9, 5.0), Cam(54.75, 24.45, 6.4)
    map_shot(img, c, cam_from=cam_a, cam_to=cam_b, year=("1971", d * 0.45),
             pins=[(*FATEH, "Oil found, 1966", 0.4)],
             highlights=[dict(area=a, at=d * (0.45 + 0.06 * i)) for i, a in enumerate(EMIRATES)],
             labels=[(54.3, 23.3, "United Arab Emirates", d * 0.78, dict(size=62, spacing=6))])
    cam = cam_move(cam_a, cam_b, ease(clamp(c["t"] / d)))
    ships(img, cam, [(54.5, 25.3), (55.2, 25.38), (55.95, 25.75), (56.5, 26.2)], c["t"],      # east, to Hormuz
          start=0.6, n=3, spacing=0.2, speed=0.075, size=2.0)
    ships(img, cam, [(54.3, 25.3), (53.6, 25.45), (52.9, 25.85), (52.2, 26.15)], c["t"],    # west, up the Gulf
          start=1.0, n=2, spacing=0.25, speed=0.07, size=2.0)
    flag(img, W * 0.8, H * 0.72, 380, prog(c["t"], d * 0.74, 0.6), t=c["T"], **UAE_FLAG)

BLOCKS = [
    # 1  In 1833, about eight hundred people from Abu Dhabi settled on a small creek on the Gulf coast.
    dict(style=map_shot, kinetic=True, args=dict(
        cam_from=GULF, cam_to=Cam(54.85, 24.85, 4.4), move=(0.0, 0.75), year=("1833", 0.3),
        labels=[(52.2, 26.9, "Arabian Gulf", 0.2, dict(italic=True, size=54))],
        pins=[(*ABU_DHABI, "Abu Dhabi", 0.8)],
        routes=[([ABU_DHABI, (54.75, 24.78), (55.05, 25.03), DUBAI], D[0] * 0.5, D[0] * 0.4, dict())])),
    # 2  That creek was Dubai.
    dict(style=map_shot, kinetic=True, args=dict(
        cam_from=Cam(55.1, 25.05, 3.0), cam_to=Cam(55.32, 25.12, 1.7),
        highlights=[dict(area="ARE/Dubay", at=0.2)],
        labels=[(55.42, 24.98, "Dubai", 0.45, dict(size=96))])),
    # 3  For the next hundred years, it lived on one thing: pearls.
    dict(style=slam_shot, args=dict(pre="For a hundred years, Dubai lived on one thing", word="pearls",
         at=D[2] * 0.72, graphic=lambda img, c: pearl(img, W / 2, H * 0.8, 62 * U, prog(c["t"], D[2] * 0.8, 0.5)))),
    # 4  Divers held their breath for minutes, dropping to the seabed again and again.   (VINTAGE, real 1911 photo)
    dict(style=sequence_shot, kinetic=True, args=dict(parts=[
        (0.0, vintage_shot, dict(photo=DIVER, zoom=(1.0, 1.12), focus=(0.45, 0.45), caption="Pearl diver, the Gulf, 1911")),
        (0.5, anim_shot, dict(kind="diver", caption="(animation)"))])),
    # 5  Most were paid very little, and many were trapped in debt.   (VOX-STYLE, real 1908 photo)
    dict(style=vox_shot, args=dict(photo=DIVERS, caption="Trapped in debt", sub="Pearl divers, 1908", at=D[4] * 0.2)),
    # 6  Then, in the 1930s, disaster.
    dict(style=card_shot, args=dict(txt="Then, in the 1930s… disaster.", size=92)),
    # 7  Cultured pearls from Japan and the Great Depression crushed the pearl trade.
    dict(style=diagram_shot, args=dict(title="Why the pearl trade collapsed",
         nodes={"a": (560, 380, "Cultured pearls from Japan", 0.2, (255, 190, 90)),
                "b": (560, 700, "The Great Depression", D[6] * 0.4, (255, 190, 90)),
                "c": (1380, 540, "Pearl trade collapses", D[6] * 0.7, (255, 90, 90))},
         links=[("a", "c", D[6] * 0.62, False), ("b", "c", D[6] * 0.62, False)])),
    # 8  In 1958, a new ruler, Sheikh Rashid, made a huge bet: he borrowed money to dredge the creek...   (EVIDENCE BOARD)
    dict(style=sequence_shot, args=dict(parts=[
        (0.0, board_shot, dict(title="SHEIKH RASHID", subtitle="Ruler of Dubai from 1958",
                               photos=[(RASHID, 560, 560, 520, 0.1, -3, "Sheikh Rashid, 1971")],
                               stamp_spec=(1300, 760, "THE BIG BET", D[7] * 0.32, dict(angle=-8, size=70, sub="DREDGE THE CREEK")))),
        (0.55, anim_shot, dict(kind="creek", caption="Dubai Creek (animation)"))])),
    # 9  In 1966, oil was found, and in 1971, Dubai helped form the United Arab Emirates.
    dict(style=uae_oil_shot),
    # 10 Then Dubai built a giant port, an airline, and the tallest building on Earth.
    dict(style=timeline_shot, args=dict(events=[("1979", "Jebel Ali Port opens", D[9] * 0.25, PORT_JA),
                                                ("1985", "Emirates airline is born", D[9] * 0.45, PLANE),
                                                ("2010", "Burj Khalifa, 828 m tall", D[9] * 0.68, BURJ)])),
    # 11 From eight hundred people, to more than three and a half million.
    dict(style=counter_shot),
    # 12 That is how a pearl village became Dubai.
    dict(style=ending_shot, kinetic=False),
]


def music():
    s = Score(doc.dur)
    st = doc.starts + [doc.dur]
    s.mood(0, st[5], "curious")
    s.mood(st[5], st[7], "dark")
    s.mood(st[7], st[9], "hopeful")
    s.mood(st[9], doc.dur, "epic", vol=0.9)
    for i in range(1, len(st) - 1):
        s.whoosh(st[i], vol=0.12)
    s.impact(st[2] + D[2] * 0.72); s.chime(st[2] + D[2] * 0.8)
    s.paper(st[4] + 0.1)
    s.impact(st[5] + 0.3, 0.5)
    s.typewriter(st[7] + 0.2, st[7] + 0.9); s.stamp(st[7] + D[7] * 0.32)
    s.pop(st[8] + 0.4)
    for i in range(6):
        s.pop(st[8] + D[8] * (0.45 + 0.06 * i))
    for k in (0.3, 0.5, 0.72):
        s.pop(st[9] + D[9] * k)
    s.riser(st[10] + 1.0, st[10] + 3.4)
    s.chime(st[11] + D[11] * 0.4)
    return s.save(os.path.join(PROJ, "renders", "dubai_music.wav"))


doc = Doc(BLOCKS, TIMING)

if __name__ == "__main__":
    os.chdir(os.path.join(PROJ, "renders"))
    doc.cli("dubai_documentary", music=music, voiceover=VO if os.path.exists(VO) else None)
