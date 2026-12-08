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
        bites=[
            (243.25, 247.97, [(0.0, 1.87, "Kekuatan kita ialah komunikasi,"),
                              (1.87, 4.72, "kerana bahasa adalah komunikasi.")]),
            (257.70, 261.00, [(0.0, 1.94, "Kita bukan dapat teori daripada bahasa,"),
                              (1.94, 3.30, "tetapi kita dapat praktikal.")]),
            (433.00, 439.62, [(0.0, 2.30, "Kita akan pastikan kursus kita ini kekal relevan"),
                              (2.30, 6.62, "dan sentiasa bersama dengan keperluan semasa negara.")]),
            (312.80, 317.95, [(0.0, 2.94, "Bagi saya, mereka yang sangat suka dengan seni bahasa,"),
                              (2.94, 5.15, "memang sangat sesuai berada di Fakulti Bahasa.")]),
        ],
    ),
}
