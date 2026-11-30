#!/bin/bash
# Pause-cut + manual edits for every clip -> tight/<stem>.mp4 (+ .cuts.json). Run from ai-video-editor/.
set -e
R=raw_footage/ain_alyaa
O=projects/makhraj/tight
T=projects/makhraj/transcript
ARGS="--quiet-db 22 --max-gap 0.4 --keep-gap 0.18"
cut() { python3 tools/cut_pauses.py "$R/$1" "$O/$2.mp4" --words "$T/$2.json" $ARGS --drop "$3" > "$O/$2.log" 2>&1; head -1 "$O/$2.log"; }
# repeated readings / long drills shortened / slips (source seconds)
cut Permulaan.mp4 Permulaan "133.4-135.15,141.2-148.4,157.15-159.6,165.45-174.6,198.55-201.7,241.75-243.6,273.5-276.15,282.5-287.2,298.7-301.3,304.6-313.2,377.05-379.85"
cut AIN_1 AIN_1 ""
cut AIN_2 AIN_2 "38.9-39.6"
cut AIN_3 AIN_3 "46.95-49.2"
cut AIN_4 AIN_4 "43.6-48.6"
cut AIN_5 AIN_5 ""
cut AIN_6 AIN_6 "18.5-20.65"
cut "AIN_7_(last)" AIN_7 ""
cut ALYAA_1 ALYAA_1 ""
cut ALYAA_2 ALYAA_2 ""
cut ALYAA_3 ALYAA_3 ""
cut ALYAA_4 ALYAA_4 "24.0-26.2"
cut ALYAA_5 ALYAA_5 "17.0-21.9"
cut ALYAA_6 ALYAA_6 ""
cut "ALYAA_7_(last)" ALYAA_7 ""
