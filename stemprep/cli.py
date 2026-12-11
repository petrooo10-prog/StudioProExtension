"""Headless use:  python -m stemprep.cli <folder-with-wavs> [--preset NAME] [--export NAME]"""
import argparse
from pathlib import Path

from . import chords, exporter, pipeline, presets


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--preset", default="Default")
    ap.add_argument("--export", metavar="SESSION_NAME")
    ap.add_argument("--songs-folder")
    ap.add_argument("--no-copy", action="store_true")
    ap.add_argument("--no-chords", action="store_true")
    a = ap.parse_args(argv)
    preset = presets.load_preset(a.preset)
    files = sorted(Path(a.folder).glob("*.wav"), key=lambda p: presets.natural_key(p.name))
    res = pipeline.analyse_files(files, preset, lambda i, n, f: print(f"[{i}/{n}] {f}"))
    print(f"\nTempo: {res.tempo.bpm} BPM (float {res.tempo.bpm_float}, conf {res.tempo.confidence}, "
          f"ref: {res.tempo_ref}, offset {res.tempo.offset_ms} ms)")
    print(f"Key:   {res.key['key']} (conf {res.key['confidence']}, alt {res.key['runner_up']})")
    for n in res.tempo_notes:
        print("  !", n)
    print()
    for t in res.tracks:
        notes = "; ".join(t.flags + t.notes)
        print(f"{t.name:<14} {t.category:<11} {t.confidence:>4}  {t.color}  fader {t.fader_db:+5.1f}  "
              f"{t.file}  {notes}")
    if a.export:
        r = exporter.export_session(a.export, res, res.tempo.bpm, res.key["key"], a.songs_folder,
                                    not a.no_copy, not a.no_chords)
        print("\nExported:", r["song"])
        print("Chords:", " ".join(chords.name(c) for c in r["chords"]) or "-")
        for n in r["notes"]:
            print("  !", n)


if __name__ == "__main__":
    main()
