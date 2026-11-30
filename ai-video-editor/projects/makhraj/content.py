"""Timeline + motion-graphic cues for the MAKHARIJUL HURUF edit. All cue times are SOURCE seconds of each
clip (as in transcript/*.json); they are mapped through tight/<stem>.cuts.json automatically.

Edit here: chapter titles, lower-thirds, panels (poster crops / lists / example words / key points),
caption fixes and the ranges where captions are hidden (syllable drills).
"""
import json
import pathlib
import re
import subprocess
from functools import lru_cache

HERE = pathlib.Path(__file__).parent
TIGHT = HERE / "tight"
TR = HERE / "transcript"

CARD_INTRO, CARD_CHAPTER, CARD_OUTRO = 5.0, 4.0, 5.0

# ---------------------------------------------------------------- structure
# ("card", {...}) or ("clip", stem, src_from, src_to, chapter_label)
STRUCTURE = [
    ("card", dict(kicker="TADABBUR SEBUTAN", title="MAKHARIJUL HURUF", sub="Tempat Keluar Huruf Arab",
                  asset="intro_diagram", dur=CARD_INTRO)),
    ("clip", "Permulaan", 0.0, 102.9, "Pengenalan · 5 Makhraj Utama"),
    ("card", dict(kicker="TEMUBUAL", letters=[("ه", "Ha'"), ("ء", "Hamzah")], title="Ha' & Hamzah",
                  dur=CARD_CHAPTER)),
    ("clip", "Permulaan", 103.0, 241.75, "Temubual 1 · Ha' & Hamzah"),
    ("clip", "Permulaan", 243.6, 999, "Temubual 2 · Ha' & Hamzah"),
    ("card", dict(kicker="SESI TUTOR", letters=[("ه", "Ha'"), ("ء", "Hamzah")], title="Sama Makhraj, Beza Sebutan",
                  dur=CARD_CHAPTER)),
] + [("clip", f"AIN_{i}", 0.0, 999, "Sesi Tutor · Ha' & Hamzah") for i in range(1, 8)] + [
    ("card", dict(kicker="SESI TUTOR", letters=[("ظ", "Zha'"), ("ض", "Dad")], title="Zha' & Dad",
                  dur=CARD_CHAPTER)),
] + [("clip", f"ALYAA_{i}", 0.0, 999, "Sesi Tutor · Zha' & Dad") for i in range(1, 8)] + [
    ("card", dict(kicker="BARAKALLAHU FIKUM", title="TERIMA KASIH", sub="Kerana menonton", asset="intro_categories",
                  dur=CARD_OUTRO)),
]

# ---------------------------------------------------------------- lower thirds (names as heard — check spelling)
LOWERS = [
    ("Permulaan", 106.8, 113.6, "Adam Darwish bin Cik Azhar", "Fakulti FIT · Engineering Product"),
    ("Permulaan", 247.0, 255.5, "Ahmad Nur Muhammad Syah bin Alawi", "Fakulti Undang-Undang & Hubungan Antarabangsa"),
    ("AIN_1", 4.4, 11.6, "Najani binti Muhammad Zawawi", "Bahasa Melayu Kontemporari dengan Media Interaktif"),
    ("ALYAA_1", 4.6, 12.6, "Nur Aizofia binti Mahmoud Al-Fatilah", "Ijazah Sarjana Muda Pengajian Islam (Syariah)"),
]

W_MAHR = ("مَهْرٌ", "Mahr", "maskahwin")
W_HUDA = ("هُدَى", "Huda", "petunjuk")
W_SAAL = ("سَأَلَ", "Sa'ala", "bertanya")
W_AMR = ("أَمْرٌ", "Amr", "urusan")
W_ZARF = ("ظَرْفٌ", "Zarfun", "hujung")
W_ZAHR = ("ظَهَرَ", "Zahara", "muncul")
W_ZLM = ("ظَلَمَ", "Zhalama", "aniaya")
W_RIYD = ("رِيَاضَةٌ", "Riyadah", "sukan")
W_DIYA = ("ضِيَاءٌ", "Diya'", "cahaya")
W_DRB = ("ضَرَبَ", "Daraba", "memukul")

# ---------------------------------------------------------------- right-hand panels
# dict(stem, t0, t1, kind, title, ...). kind: image(asset, dot) | list(items) | words(words) | points(points, asset)
PANELS = [
    dict(stem="Permulaan", t0=0.6, t1=8.2, kind="image", title="Makharijul Huruf", asset="intro_diagram"),
    dict(stem="Permulaan", t0=11.8, t1=90.6, kind="list", title="5 Makhraj Utama", items=[
        (12.6, 1, "Al-Khaisyum", "Rongga hidung · dengung (ghunnah)", "ن م"),
        (23.9, 2, "Al-Jauf", "Rongga mulut · huruf mad", "ا و ي"),
        (35.8, 3, "Al-Halq", "Kerongkong · 3 bahagian", "ء ه ع ح غ خ"),
        (63.7, 4, "Al-Lisan", "Lidah · paling banyak huruf", "ق ك ج ش"),
        (75.9, 5, "Asy-Syafatain", "Dua bibir", "ف و ب م")]),
    # Temubual 1
    dict(stem="Permulaan", t0=128.9, t1=137.2, kind="words", title="Contoh Huruf Ha'",
         words=[(129.9, *W_MAHR), (131.9, *W_HUDA)]),
    dict(stem="Permulaan", t0=152.4, t1=160.0, kind="words", title="Contoh Huruf Hamzah",
         words=[(153.4, *W_SAAL), (155.2, *W_AMR)]),
    dict(stem="Permulaan", t0=201.3, t1=234.0, kind="points", title="Ha' vs Hamzah", points=[
        (202.3, "Kedua-duanya keluar dari pangkal halkum (kerongkong)"),
        (214.7, "Ha': tahan sedikit aliran udara, bunyi lembut"),
        (220.9, "Hamzah: aliran udara berhenti sejenak, bunyi jelas"),
        (227.9, "Hamzah ada sedikit getaran, Ha' tiada")]),
    # Temubual 2
    dict(stem="Permulaan", t0=270.6, t1=277.0, kind="words", title="Contoh Huruf Hamzah",
         words=[(271.6, *W_SAAL), (272.6, *W_AMR)]),
    dict(stem="Permulaan", t0=293.1, t1=302.2, kind="words", title="Contoh Huruf Ha'",
         words=[(294.1, *W_MAHR), (296.2, *W_HUDA)]),
    dict(stem="Permulaan", t0=352.0, t1=397.5, kind="points", title="Proses Sebutan", points=[
        (353.0, "Hamzah keluar dari pangkal kerongkong"),
        (356.0, "Hamzah: ada getaran pada peti suara"),
        (372.9, "Hamzah: bergetar dahulu, kemudian terus keluar"),
        (379.9, "Ha': keluar terus melalui laluan udara")]),
    # AIN — Ha' & Hamzah
    dict(stem="AIN_2", t0=6.7, t1=31.0, kind="image", title="Makhrajul Huruf", asset="intro_diagram"),
    dict(stem="AIN_3", t0=0.0, t1=17.2, kind="image", title="Huruf Ha'", asset="ha_makhraj", dot=(0.58, 0.49)),
    dict(stem="AIN_3", t0=21.0, t1=39.0, kind="points", title="Cara Sebutan Ha'", points=[
        (22.0, "Tahan sedikit aliran udara pada akhir tekak"),
        (28.0, "Bunyikan dengan lembut")], asset="ha_tips"),
    dict(stem="AIN_3", t0=39.2, t1=46.9, kind="words", title="Contoh Huruf Ha'", words=[(40.6, *W_HUDA), (41.2, *W_MAHR)]),
    dict(stem="AIN_4", t0=0.0, t1=37.3, kind="points", title="Huruf Hamzah", points=[
        (8.0, "Keluar dari dalam tekak, sama seperti Ha'"),
        (17.0, "Hentian suara yang jelas sebelum bunyi vokal"),
        (29.4, "Ha' pula aliran udara yang lembut")], asset="hamzah_makhraj"),
    dict(stem="AIN_4", t0=39.4, t1=43.5, kind="words", title="Contoh Huruf Hamzah", words=[(40.4, *W_AMR), (41.8, *W_SAAL)]),
    dict(stem="AIN_5", t0=13.0, t1=27.2, kind="points", title="Kenapa Makhraj Penting?", points=[
        (14.0, "Supaya bacaan Al-Quran tidak tersalah maksud")]),
    dict(stem="AIN_6", t0=14.8, t1=32.4, kind="words", title="Bandingkan Bunyi", words=[(15.7, *W_MAHR), (16.6, *W_AMR)]),
    dict(stem="AIN_7", t0=6.0, t1=44.0, kind="points", title="Rumusan", points=[
        (6.1, "Setiap huruf hijaiyah ada makhraj & cara sebutan tersendiri"),
        (16.8, "Ha' & Hamzah keluar dari tempat yang sama"),
        (22.9, "…tetapi berbeza cara penghasilan bunyi")]),
    # ALYAA — Zha' & Dad
    dict(stem="ALYAA_2", t0=0.0, t1=15.2, kind="image", title="Huruf Zha'", asset="zha_makhraj", dot=(0.54, 0.51)),
    dict(stem="ALYAA_2", t0=15.3, t1=22.5, kind="words", title="Contoh Huruf Zha'",
         words=[(15.4, *W_ZARF), (16.6, *W_ZAHR), (17.4, *W_ZLM)]),
    dict(stem="ALYAA_3", t0=0.0, t1=18.2, kind="image", title="Huruf Dad", asset="dad_makhraj", dot=(0.275, 0.555)),
    dict(stem="ALYAA_3", t0=18.3, t1=24.6, kind="words", title="Contoh Huruf Dad",
         words=[(18.5, *W_RIYD), (19.2, *W_DIYA), (19.9, *W_DRB)]),
    dict(stem="ALYAA_4", t0=0.0, t1=23.0, kind="points", title="Beza Zha' & Dad", points=[
        (5.5, "Zha': hujung lidah ke arah hujung gigi atas"),
        (11.4, "Dad: tepi lidah pada geraham atas"),
        (15.7, "Kedua-duanya tebal, tetapi tempat keluarnya berbeza")], asset="dad_tips"),
    dict(stem="ALYAA_5", t0=7.6, t1=16.0, kind="points", title="Mana Lebih Sukar?", points=[
        (8.6, "Huruf Dad"), (10.7, "Sebutannya lebih kuat dan tebal")]),
    dict(stem="ALYAA_6", t0=7.8, t1=24.0, kind="words", title="Dad & Zha'", words=[(8.8, *W_DRB), (10.0, *W_ZLM)]),
]

# drills / readings where Whisper text is unreliable: hide captions, show a badge instead
BADGES = [
    ("Permulaan", 137.9, 141.4, "Latihan sebutan huruf Ha'"),
    ("Permulaan", 162.3, 165.6, "Latihan sebutan huruf Hamzah"),
    ("Permulaan", 279.9, 282.6, "Latihan sebutan huruf Hamzah"),
    ("Permulaan", 302.2, 304.7, "Latihan sebutan huruf Ha'"),
]
HIDE = {
    "Permulaan": [(129.8, 135.2), (137.9, 148.6), (153.3, 159.7), (162.3, 174.5), (241.6, 243.7), (271.5, 276.3),
                  (279.9, 287.4), (294.0, 313.3)],
    "AIN_3": [(40.5, 43.0), (46.9, 49.3)], "AIN_4": [(40.3, 48.6)], "AIN_6": [(15.6, 20.7)],
    "ALYAA_2": [(15.3, 18.6)], "ALYAA_3": [(18.4, 21.0)], "ALYAA_6": [(8.2, 11.4)],
}

# caption corrections (Whisper -> correct term)
FIX = {"runnah": "ghunnah", "al-jawf": "al-Jauf", "alisan": "al-Lisan", "mahras": "makhraj",
       "asyapatain": "asy-Syafatain", "asyapatan": "asy-Syafatain", "khaw": "kha'", "aqsalhar": "aqsal halq",
       "tegak": "tekak", "hanzah": "Hamzah", "hanid": "Ha'", "huru": "huruf", "han": "Ha'", "hak": "Ha'",
       "h": "Ha'", "temubuai": "temubual", "makhrajik": "makhraj", "doi": "Dad", "dot": "Dad", "zuat": "Zha'",
       "tuat": "Dad", "zot": "Zha'", "bah": "Ba", "shin": "syin", "mat": "mad", "sedih": "sudi"}
FIX_AT = {  # (stem, word start ~) -> replacement (None = hide word)
    ("AIN_2", 30.3): "Hamzah", ("ALYAA_4", 11.4): "Dad", ("AIN_7", 26.0): "bunyi", ("AIN_3", 31.5): "ha",
    ("AIN_5", 12.9): "al-Quran", ("Permulaan", 381.0): "Ha'", ("Permulaan", 400.0): "temubual",
    ("Permulaan", 400.6): None,
}
FIX_TEXT = {"Contemporary": "Kontemporari", "Interactive": "Interaktif", "Kurs": "Kursus", "Pengajar": "Pengajian"}


# ---------------------------------------------------------------- helpers
@lru_cache(None)
def cuts(stem):
    return json.loads((TIGHT / f"{stem}.cuts.json").read_text())


def remap(stem, t, strict=False):
    """source -> tight time. strict: None if t was cut out."""
    out = 0.0
    for s, e in cuts(stem)["keep"]:
        if t < s:
            return None if strict else out
        if t <= e:
            return out + (t - s)
        out += e - s
    return None if strict else out


@lru_cache(None)
def size_of(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                        "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout.strip().split(",")
    return int(r[0]), int(r[1])


def words_of(stem):
    data = json.loads((TR / f"{stem}.json").read_text())
    out = []
    for seg in data["segments"]:
        sent = []
        for w in seg["words"]:
            txt, st, en = w["word"].strip(), w["start"], w["end"]
            if txt.startswith("-") and sent:
                sent[-1][0] += txt
                sent[-1][2] = en
                continue
            sent.append([txt, st, en])
        out.append(sent)
    return out


def fix_word(stem, w, st):
    for (s_, t_), rep in FIX_AT.items():
        if s_ == stem and abs(st - t_) < 0.25:
            return rep
    m = re.match(r"^([\w'\-]+)(\W*)$", w)
    core, tail = (m.group(1), m.group(2)) if m else (w, "")
    if core.lower() in FIX:
        core = FIX[core.lower()]
    core = FIX_TEXT.get(core, core)
    return core + tail


# ---------------------------------------------------------------- timeline
def timeline():
    segs, clips, cuts_at, t = [], [], [], 0.0
    chap_start, last_chap = 0.0, None
    for item in STRUCTURE:
        if item[0] == "card":
            segs.append(dict(kind="card", start=t, end=t + item[1]["dur"], card=item[1]))
            t += item[1]["dur"]
            continue
        _, stem, a, b, chapter = item
        b = min(b, cuts(stem)["source_duration"])
        ia, ib = remap(stem, a), remap(stem, b)
        if chapter != last_chap:
            chap_start, last_chap = t, chapter
        seg = dict(kind="clip", stem=stem, path=TIGHT / f"{stem}.mp4", inp=ia, dur=ib - ia, start=t,
                   end=t + ib - ia, src0=a, src1=b, chapter=chapter, chap_start=chap_start)
        if clips:
            cuts_at.append(t)
        segs.append(seg)
        clips.append(seg)
        t += ib - ia

    def g(stem, ts):
        """global time of a source time in stem (None if not in timeline)."""
        for s in clips:
            if s["stem"] == stem and s["src0"] - 0.5 <= ts <= s["src1"] + 0.5:
                r = remap(stem, ts)
                return s["start"] + (r - s["inp"])
        return None

    panels = []
    for p in PANELS:
        q = dict(p)
        q["t0"], q["t1"] = g(p["stem"], p["t0"]), g(p["stem"], p["t1"])
        if q["t0"] is None or q["t1"] is None:
            continue
        if "items" in p:
            q["items"] = [(g(p["stem"], it[0]),) + tuple(it[1:]) for it in p["items"]]
        if "words" in p:
            q["words"] = [(g(p["stem"], w[0]),) + tuple(w[1:]) for w in p["words"]]
        if "points" in p:
            q["points"] = [(g(p["stem"], x[0]), x[1]) for x in p["points"]]
        panels.append(q)
    lowers = [dict(t0=g(s, a), t1=g(s, b), name=n, role=r) for s, a, b, n, r in LOWERS]
    badges = [dict(t0=g(s, a), t1=g(s, b), text=x) for s, a, b, x in BADGES if g(s, a) is not None]

    captions = []
    for s in clips:
        stem = s["stem"]
        hide = HIDE.get(stem, [])
        for sent in words_of(stem):
            words = []
            for w, ws, we in sent:
                if not (s["src0"] <= ws < s["src1"]) or any(a <= ws < b for a, b in hide):
                    continue
                gs = remap(stem, ws, strict=True)
                if gs is None:
                    continue
                fw = fix_word(stem, w, ws)
                if fw is None:
                    continue
                ge = remap(stem, we) or gs
                words.append((fw, s["start"] + gs - s["inp"], s["start"] + max(gs + 0.08, ge) - s["inp"]))
            # chunks of <= 7 words / ~46 chars
            cur = []
            for w in words:
                if cur and (len(cur) >= 7 or sum(len(x[0]) + 1 for x in cur) + len(w[0]) > 46):
                    captions.append(cur)
                    cur = []
                cur.append(w)
            if cur:
                captions.append(cur)
    groups = []
    for i, c in enumerate(captions):
        end = c[-1][2] + 0.4
        if i + 1 < len(captions):
            end = min(end, captions[i + 1][0][1] - 0.081)
        groups.append(dict(words=c, start=c[0][1] - 0.08, end=end))

    def at(tt):
        for s in segs:
            if s["start"] <= tt < s["end"]:
                return s
        return segs[-1]

    return dict(segments=segs, clips=clips, cuts=cuts_at, duration=t, at=at, panels=panels, lowers=lowers,
                badges=badges, captions=groups, g=g)


if __name__ == "__main__":
    T = timeline()
    print(f"duration {T['duration'] / 60:.2f} min, {len(T['clips'])} clip segments, {len(T['captions'])} captions")
    for s in T["segments"]:
        print(f"{s['kind']:5s} {s['start']:7.1f}-{s['end']:7.1f}  {s.get('stem', '')} {s.get('chapter', s.get('card', {}).get('title', ''))}")
