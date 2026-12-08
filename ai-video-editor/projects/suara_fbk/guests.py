"""Per-guest settings for teaser.py (python teaser.py <guest> render)."""
from soundbites import SOUNDBITES as FIRDAUS_BITES

GUESTS = {
    "firdaus": dict(
        interview="reference/dekan_rujukan.mp4",
        cutout="firdaus_cutout.png",
        name=["DR. MOHD FIRDAUS YAHAYA"],
        roles=["TIMBALAN DEKAN (HEPA)", "FAKULTI BAHASA DAN KOMUNIKASI"],
        photo_cx=0.72,
        focus=(0.44, 0.47), zoom=(1.18, 1.25),
        bites=FIRDAUS_BITES,
    ),
    "salwa": dict(
        interview="raw_footage/suara_fbk/salwa_interview.mp4",
        cutout="salwa_cutout.png",
        name=["DR. SITI SALWA", "BINTI MOHD NOOR"],
        roles=["TIMBALAN DEKAN AKADEMIK DAN SISWAZAH", "FAKULTI BAHASA DAN KOMUNIKASI"],
        photo_cx=0.76,
        focus=(0.50, 0.50), zoom=(1.22, 1.30),
        card_dur=3.9,
        bites=[],            # filled after reviewing the transcript
    ),
}
