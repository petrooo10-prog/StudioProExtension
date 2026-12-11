"""Writes a Studio Pro 8 .song (ZIP of XML) from analysed stems.

Derived from sample sessions (empty / waves / fader / tempo+key+chords+import). Verified facts:
  tempo      : TempoMapSegment tempo = 60/BPM ; envelope point = (BPM-10)/390
  fader      : AudioTrackChannel gain = 10^(dB/20)
  colour     : "AABBGGRR" hex (alpha first, then BLUE, GREEN, RED)
  no stretch : MediaTrack tempoFollow="0" timeFormat="0" -> events positioned/sized in SECONDS
  key / chord: KeySignatureMap + ChordTrack, roots on the circle of fifths (C=0,G=1,...,F=-1)
Not yet verified inside Studio One: 'major' scale keyword, chord types other than major/minor.
"""
import base64
import io
import math
import re
import uuid
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from .template_data import EMPTY_SONG_B64

_TPL = zipfile.ZipFile(io.BytesIO(base64.b64decode(EMPTY_SONG_B64)))
_GENERATED = {"metainfo.xml", "Song/song.xml", "Song/mediapool.xml", "Devices/audiomixer.xml",
              "Devices/mixerconsole.xml", "notepad.xml"}


def tpl(name):
    return _TPL.read(name).decode("utf-8-sig").replace("\r\n", "\n")


def guid():
    return "{%s}" % str(uuid.uuid4()).upper()


def q(s):                       # XML attribute escape
    return escape(str(s), {'"': "&quot;"})


def num(x):
    return "%.50g" % x


def argb(hex_rgb):
    h = hex_rgb.lstrip("#")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return ("FF" + b + g + r).upper()


def fifths(pc, center=0):
    f = (7 * pc) % 12
    return min((f - 12, f, f + 12), key=lambda r: (abs(r - center), r))


def file_url(path):
    raw = str(path)
    if re.match(r"^[A-Za-z]:[\\/]", raw):                 # already a Windows drive path
        return "file:///" + raw.replace("\\", "/")
    p = Path(path).resolve().as_posix()
    return "file://" + p if p.startswith("/") else "file:///" + p


def safe_name(s):
    return re.sub(r'[<>:"/\\|?*]+', "_", s).strip(" .") or "Track"


NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def parse_key(k):
    parts = (k or "").split()
    if len(parts) == 2 and parts[0] in NOTE_NAMES and parts[1].lower() in ("major", "minor"):
        return NOTE_NAMES.index(parts[0]), parts[1].lower()
    return None


def key_center(key):
    """Fifths position of the key's relative-major tonic, used to pick sharp/flat spellings."""
    if not key:
        return 0
    tonic, mode = key
    major_pc = tonic if mode == "major" else (tonic + 3) % 12
    f = (7 * major_pc) % 12
    return f if f <= 6 else f - 12


class SongTrack:
    """Everything the writer needs for one audio track."""
    def __init__(self, name, file, media_path, frames, sr, channels, bits, is_float, peak, color,
                 fader_db):
        self.name, self.file, self.media_path = name, file, media_path
        self.frames, self.sr, self.channels, self.bits = frames, sr, channels, bits
        self.is_float, self.peak, self.color, self.fader_db = is_float, peak, color, fader_db
        self.track_id, self.channel_id, self.clip_id = guid(), guid(), guid()
        self.comb_id, self.panner_id = guid(), guid()


def _chord_xml(events, key, tpl_uid):
    key_t = parse_key(key)
    center = key_center(key_t)
    hidden = '<Attributes x:id="attributes" hidden="1"/>' if not events else \
        '<Attributes x:id="attributes" height="28"/>'
    out = ['<ChordTrack version="1" timeFormat="2" color="FFAB641A" followEnabled="1" '
           'trackPlaybackEnabled="0"\n\t\t\t            chordAuditionEnabled="1" playbackOctave="5" '
           'playbackVelocity="0.800000011920928955078125"\n\t\t\t            chordDisplayMode="1" '
           'chordDisplayStyle="1">', "\t\t\t\t" + hidden]
    for e in sorted(events, key=lambda e: -e["start"]):
        minor = e["quality"] == "min"
        iv = "1 0 0 3 0 0 0 5 0 0 0 0" if minor else "1 0 0 0 3 0 0 5 0 0 0 0"
        st = '' if e["start"] == 0 else ' start="%s"' % num(e["start"])
        out.append('\t\t\t\t<ChordEvent%s timeFormat="2" length="%s">' % (st, num(e["length"])))
        out.append('\t\t\t\t\t<Attributes x:id="chord" root="%d" intervals="%s" type="%d"/>'
                   % (fifths(e["root"], center), iv, 1 if minor else 0))
        out.append("\t\t\t\t</ChordEvent>")
    out.append('\t\t\t\t<UID x:id="channelID" uid="%s"/>' % tpl_uid)
    if key_t:
        out.append('\t\t\t\t<Attributes x:id="key" root="%d" scale="%s"/>'
                   % (fifths(key_t[0], center if key_t[1] == "major" else center), key_t[1]))
    out.append("\t\t\t</ChordTrack>")
    return "\n".join(out)


def _media_track(i, t, ename):
    ch = "Mono" if t.channels == 1 else "Stereo"
    cid = t.channel_id
    return (
        f'<MediaTrack mediaType="Audio" tempoFollow="0" materialMode="0" trackNumber="{i}" layersFollow="1" '
        f'followLayerName="0"\n\t\t\t            followGlobalTransposition="0" version="1" trackID="{t.track_id}"\n'
        f'\t\t\t            timeFormat="0" name="{q(t.name)}" color="{argb(t.color)}">\n'
        f'\t\t\t\t<SpeakerSetup x:id="trackFormat" type="{ch}"/>\n'
        f'\t\t\t\t<UID x:id="channelID" uid="{cid}"/>\n'
        f'\t\t\t\t<Attributes x:id="AutomationRegionList" visible="0">\n'
        f'\t\t\t\t\t<AutomationRegion title="Volume" identity="param:///AudioMixer/{cid}/volume"\n'
        f'\t\t\t\t\t                  metaIdentity="AudioTrackChannel/volume" userRenamed="0"\n'
        f'\t\t\t\t\t                  color="FFFFD829" mute="0">\n'
        f'\t\t\t\t\t\t<Url x:id="points" type="1" url="media:///Envelopes/{q(ename)}/Volume.envelopex"/>\n'
        f'\t\t\t\t\t</AutomationRegion>\n'
        f'\t\t\t\t\t<AutomationRegion title="Pan L/R" identity="param:///AudioMixer/{cid}/Panner/panX1"\n'
        f'\t\t\t\t\t                  metaIdentity="AudioPanner/panX1" userRenamed="0" color="FFC7FF3A"\n'
        f'\t\t\t\t\t                  mute="0">\n'
        f'\t\t\t\t\t\t<Url x:id="points" type="1" url="media:///Envelopes/{q(ename)}/Pan L_R.envelopex"/>\n'
        f'\t\t\t\t\t</AutomationRegion>\n'
        f'\t\t\t\t</Attributes>\n'
        f'\t\t\t\t<List x:id="Events">\n'
        f'\t\t\t\t\t<AudioEvent clipID="{t.clip_id}" timeFormat="0" length="{num(t.frames / t.sr)}"\n'
        f'\t\t\t\t\t            name="{q(Path(t.file).stem)}" speed="1" transpose="0" tune="0" normalize="0"\n'
        f'\t\t\t\t\t            modification="0"/>\n'
        f'\t\t\t\t</List>\n'
        f'\t\t\t</MediaTrack>')


def _audio_clip(t, bpm):
    st = ' sampleType="1"' if t.is_float else ""
    return (
        f'<AudioClip mediaID="{t.clip_id}" useCount="1" peak="{num(t.peak)}">\n'
        f'\t\t\t\t<Url x:id="path" type="1" url="{q(file_url(t.media_path))}"/>\n'
        f'\t\t\t\t<AudioTempoMap x:id="tempoMap" tempoApproved="1">\n'
        f'\t\t\t\t\t<AudioTempoMapSegment offset="0" tempo="{num(60.0 / bpm)}"/>\n'
        f'\t\t\t\t</AudioTempoMap>\n'
        f'\t\t\t\t<Attributes x:id="format" frameCount="{t.frames}" sampleRate="{t.sr}" '
        f'numChannels="{t.channels}" bitDepth="{t.bits}"{st}/>\n'
        f'\t\t\t\t<List x:id="modifications">\n'
        f'\t\t\t\t\t<AudioModification id="0">\n'
        f'\t\t\t\t\t\t<List x:id="propertySets">\n'
        f'\t\t\t\t\t\t\t<AudioBendProperties threshold="0.2000000000000000111022302462515654042363166809082" visible="0"/>\n'
        f'\t\t\t\t\t\t\t<AudioChordProperties tuningFrequency="440"/>\n'
        f'\t\t\t\t\t\t</List>\n'
        f'\t\t\t\t\t</AudioModification>\n'
        f'\t\t\t\t</List>\n'
        f'\t\t\t</AudioClip>')


def _mixer(tracks):
    mx = tpl("Devices/audiomixer.xml")
    np_ = tpl("notepad.xml")
    ids = {m.group(2): m.group(1) for m in re.finditer(r'id="(\{[^}]+\})" title="([^"]+)"', np_)}
    g0 = mx.index('<ChannelGroup name="AudioTrack"')
    g1 = mx.index("</ChannelGroup>", g0)
    group = mx[g0:g1]
    first = re.search(r"<AudioTrackChannel .*?</AudioTrackChannel>", group, re.S)
    head, base, tail = group[:first.start()], first.group(0), group[group.rindex("</AudioTrackChannel>") + len("</AudioTrackChannel>"):]
    guids = re.findall(r"\{[0-9A-F-]{36}\}", base)          # chan, main, comb, panner, input
    chan0, comb0, panner0 = guids[0], guids[2], guids[3]
    chans = []
    for n, t in enumerate(tracks, 1):
        c = base
        c = re.sub(r'gain="[^"]*"', 'gain="%s"' % num(10 ** (t.fader_db / 20.0)), c, count=1)
        c = re.sub(r'name="Channel\d+"', 'name="Channel%02d"' % n, c, count=1)
        c = re.sub(r'label="[^"]*"', 'label="%s"' % q(t.name), c, count=1)
        c = re.sub(r'color="[^"]*"', 'color="%s"' % argb(t.color), c, count=1)
        c = re.sub(r'(<SpeakerSetup x:id="speakerType" type=")\w+(")',
                   r"\g<1>%s\g<2>" % ("Mono" if t.channels == 1 else "Stereo"), c, count=1)
        c = c.replace(chan0, t.channel_id).replace(comb0, t.comb_id).replace(panner0, t.panner_id)
        c = re.sub(r'panMode="\d"', 'panMode="%d"' % (1 if t.channels == 1 else 2), c, count=1)
        inp = ("Input L", ids["Input L"]) if t.channels == 1 else ("Input L+R", ids["Input L+R"])
        c = re.sub(r'objectID="\{[0-9A-F-]{36}\}/Output" friendlyName="[^"]*"',
                   'objectID="%s/Output" friendlyName="%s"' % (inp[1], inp[0]), c, count=1)
        chans.append(c)
    return mx[:g0] + head + "\n\t\t\t".join(chans) + tail + mx[g1:], ids


def _mixerconsole(tracks, ids):
    mc = tpl("Devices/mixerconsole.xml")
    order = [(ids["Input L+R"], 0), (ids["Input L"], 1), (ids["Input R"], 2)]
    order += [(t.channel_id, 3 + i) for i, t in enumerate(tracks)]
    order += [(ids["Main"], 3 + len(tracks))]
    secs = []
    for g, o in sorted(order, key=lambda x: x[0].strip("{}").replace("-", "")):
        secs.append('\t\t<Section path="%s">\n\t\t\t<Attributes visible="1" expanded="0" order="%d"/>\n\t\t</Section>'
                    % (g.strip("{}").replace("-", ""), o))
    mc = re.sub(r'(<Attributes x:id="channelSettings" version="1">\n).*?(\n\t</Attributes>)',
                lambda m: m.group(1) + "\n".join(secs) + m.group(2), mc, count=1, flags=re.S)
    vis = "\n".join('\t\t\t\t<UID uid="%s"/>' % t.channel_id for t in tracks)
    mc = re.sub(r'(<List x:id="visible">\n).*?(\n\t\t\t</List>)',
                lambda m: m.group(1) + vis + m.group(2), mc, flags=re.S)
    return mc


def build_files(session_name, tracks, bpm, key="", chords=(), song_path=""):
    """tracks: list[SongTrack]. Returns ordered {archive_name: bytes}."""
    bpm = int(bpm)
    kt = parse_key(key)
    center = key_center(kt)
    sr = max(set(t.sr for t in tracks), key=[t.sr for t in tracks].count) if tracks else 48000
    longest = max((t.frames / t.sr for t in tracks), default=0.0)
    beats = longest * bpm / 60.0
    tz_end = int(math.ceil((beats + 64) / 64.0) * 64)

    # --- song.xml
    s = tpl("Song/song.xml")
    s = re.sub(r'(<EnvelopePoint value=")[^"]*(")', r"\g<1>%s\g<2>" % num((bpm - 10) / 390.0), s, count=1)
    s = re.sub(r'(tempo=")[^"]*(")', r"\g<1>%s\g<2>" % num(60.0 / bpm), s, count=1)
    s = re.sub(r'(sampleRate=")\d+(")', r"\g<1>%d\g<2>" % sr, s, count=1)
    if kt:
        s = re.sub(r'<Attributes root="\d+" scale="[^"]*" start="0" anchor="1"/>',
                   '<Attributes root="%d" scale="%s" start="0" anchor="1"/>' % (fifths(kt[0], center), kt[1]),
                   s, count=1)
    s = re.sub(r'(<TimeZone start="0" end=")\d+(")', r"\g<1>%d\g<2>" % tz_end, s, count=1)
    chord_uid = re.search(r"<ChordTrack.*?uid=\"(\{[^}]+\})\"", s, re.S).group(1)
    s = re.sub(r"<ChordTrack .*?</ChordTrack>", lambda m: _chord_xml(list(chords), key, chord_uid), s,
               count=1, flags=re.S)
    names, used = [], set()
    for t in tracks:
        base = safe_name(t.name)
        e, k = base, 2
        while e.lower() in used:
            e, k = f"{base}_{k}", k + 1
        used.add(e.lower())
        names.append(e)
    mts = "\n\t\t\t".join(_media_track(i, t, e) for i, (t, e) in enumerate(zip(tracks, names), 1))
    a = s.index("<MediaTrack ")
    b = s.rindex("</MediaTrack>") + len("</MediaTrack>")
    s = s[:a] + mts + s[b:]

    # --- mediapool.xml
    mp = tpl("Song/mediapool.xml")
    clips = "\n\t\t\t".join(_audio_clip(t, bpm) for t in tracks)
    folder = '<Attributes x:id="rootFolder">\n\t\t<MediaFolder name="Audio">\n\t\t\t%s\n\t\t</MediaFolder>\n\t\t<MediaFolder name="Music"/>\n\t</Attributes>' % clips
    mp = mp.replace('<Attributes x:id="rootFolder"/>', folder, 1)
    mp = re.sub(r'(<Attributes x:id="documentPath" type="1" url=")[^"]*(")',
                lambda m: m.group(1) + q(file_url(song_path)) + m.group(2), mp, count=1)

    # --- mixer, console, notepad, metainfo
    mixer, ids = _mixer(tracks)
    console = _mixerconsole(tracks, ids)
    np_ = tpl("notepad.xml")
    items = re.findall(r"\t<NotepadItem [^>]*/>", np_)[:4]
    items += ['\t<NotepadItem id="%s" title="%s" text=""/>' % (t.track_id, q(t.name)) for t in tracks]
    np_ = np_[:np_.index("<NotepadData>") + len("<NotepadData>")] + "\n" + "\n".join(items) + "\n</NotepadData>\n"
    meta = tpl("metainfo.xml")
    def setattr_(txt, key_, val):
        return re.sub(r'(<Attribute id="%s" value=")[^"]*(")' % re.escape(key_),
                      lambda m: m.group(1) + q(val) + m.group(2), txt)
    meta = setattr_(meta, "Media:Artist", "")
    meta = setattr_(meta, "Document:Creator", "StemPrep")
    meta = setattr_(meta, "Document:Title", session_name)
    meta = setattr_(meta, "Media:SampleRate", str(sr))
    meta = setattr_(meta, "Media:Tempo", str(bpm))
    meta = setattr_(meta, "Media:KeySignature", "%s %s" % (NOTE_NAMES[kt[0]], kt[1].capitalize()) if kt else "-")
    meta = setattr_(meta, "Media:TrackCount", str(len(tracks)))
    meta = setattr_(meta, "Media:Length", num(longest))

    generated = {"metainfo.xml": meta, "Song/song.xml": s, "Song/mediapool.xml": mp,
                 "Devices/audiomixer.xml": mixer, "Devices/mixerconsole.xml": console, "notepad.xml": np_}
    out = {}
    for name in _TPL.namelist():
        if name.startswith("Envelopes/") or name.endswith("/"):
            continue
        if name in generated:
            out[name] = ("\ufeff" + generated[name].replace("\n", "\r\n")).encode("utf-8")
        else:
            out[name] = _TPL.read(name)
    vol, pan = _TPL.read("Envelopes/bass/Volume.envelopex"), _TPL.read("Envelopes/bass/Pan L_R.envelopex")
    for e in names:
        out[f"Envelopes/{e}/Volume.envelopex"] = vol
        out[f"Envelopes/{e}/Pan L_R.envelopex"] = pan
    return out


def write_song(path, files):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return path
