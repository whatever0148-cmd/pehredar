"""Cuts an Open Agentic Web demo video from Ahmed's face take and Claude's screen clips.

Usage:
  python3 assemble.py [--in DIR] [--out FILE] [--no-burn]

DIR (default ./recordings) holds:
  face.mov (or .mp4/.m4v)   Ahmed reading every line of shots.json to the camera,
                            in order, with a pause of about 1 s between lines.
                            It is split at the longest pauses, one part per line.
  or face01.mov ... faceNN  one take per line instead.
The screen clips named in shots.json live in ./screens.

For each line the voice is always Ahmed's. A FACE line shows his face full frame.
A SCREEN line shows the screen clip, fitted to how long he talks (sped up to at
most 1.6x, or holding its last frame), with his face in a small box top right.
A SCREEN line whose clip is missing falls back to his face and is reported.
With no face take at all, it renders a timing animatic (silence at 150 wpm).
Captions come from the script, timed to his real line lengths, and are burned
in unless --no-burn. Needs only ffmpeg/ffprobe and Python 3.8+.
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FPS, W, H = 30, 1920, 1080
WPS = 150 / 60.0
PIP_W = 392  # page content ends at x=1490, so the box sits just right of it


def run(cmd, cwd=None):
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    if r.returncode != 0:
        sys.exit("ffmpeg failed:\n" + " ".join(cmd) + "\n" + r.stderr[-2500:])
    return r


def duration(path):
    if shutil.which("ffprobe"):
        r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path])
        try:
            return float(r.stdout.strip())
        except ValueError:
            pass
    # no ffprobe (his Mac) or no duration in the header: decode once and read the last time
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-f", "null", "-"], capture_output=True, text=True)
    times = re.findall(r"time=(\d+):(\d+):([\d.]+)", r.stderr)
    if not times:
        sys.exit("could not read the duration of " + path)
    h, m, sec = times[-1]
    return int(h) * 3600 + int(m) * 60 + float(sec)


def font(bold=False):
    for f in (["/usr/share/fonts/opentype/inter/Inter-SemiBold.otf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf"] if bold else
              ["/usr/share/fonts/opentype/inter/Inter-Regular.otf", "/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf"]):
        if os.path.exists(f):
            return f
    return "/System/Library/Fonts/Helvetica.ttc"


def find(d, stem, exts=(".mov", ".mp4", ".m4v", ".MOV", ".MP4", ".webm")):
    for e in exts:
        p = os.path.join(d, stem + e)
        if os.path.exists(p):
            return p
    return None


def split_take(path, n):
    """Return n (start, end) pairs, cutting at the n-1 longest pauses."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-vn", "-af", "highpass=f=80,silencedetect=noise=-33dB:d=0.55", "-f", "null", "-"],
                       capture_output=True, text=True)
    st = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r.stderr)]
    en = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    total = duration(path)
    gaps = list(zip(st, en))
    lead = gaps[0][1] if gaps and gaps[0][0] < 0.2 else 0.0
    tail = gaps[-1][0] if gaps and gaps[-1][1] > total - 0.2 else total
    inner = sorted([g for g in gaps if g[0] > lead + 0.3 and g[1] < tail - 0.3], key=lambda g: g[0] - g[1])
    if len(inner) < n - 1:
        sys.exit(f"Found {len(inner)} pauses in {os.path.basename(path)}, need {n - 1}. Leave a clear 1 s pause between lines, or record face01..face{n:02d}.")
    cuts = sorted(inner[: n - 1])
    out, prev = [], max(0.0, lead - 0.25)
    for s, e in cuts:
        out.append((prev, s + 0.25)); prev = max(e - 0.25, s + 0.25)
    out.append((prev, min(total, tail + 0.35)))
    return out


def srt_time(t):
    ms = int(round(t * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def chunks(text, max_words=7):
    words, out, cur = text.split(), [], []
    for w in words:
        cur.append(w)
        if len(cur) >= max_words or (w[-1] in ".?!:," and len(cur) >= 4):
            out.append(" ".join(cur)); cur = []
    if cur:
        out.append(" ".join(cur))
    return out


FACE_VF = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={FPS}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="indir", default=os.path.join(HERE, "recordings"))
    ap.add_argument("--out", default=None)
    ap.add_argument("--no-burn", action="store_true")
    a = ap.parse_args()
    cfg = json.load(open(os.path.join(HERE, "shots.json")))
    shots, screens = cfg["shots"], os.path.join(HERE, "screens")
    out_path = a.out or os.path.join(HERE, cfg["output"])
    os.makedirs(a.indir, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="oaw-video-")
    try:
        take = find(a.indir, "face")
        parts = []  # (file, start, end) per line, or None
        if take:
            parts = [(take, s, e) for s, e in split_take(take, len(shots))]
        else:
            parts = [(f, 0.0, duration(f)) if f else None for f in (find(a.indir, f"face{i:02d}") for i in range(1, len(shots) + 1))]
        segs, srt, t, report = [], [], 0.0, []
        for i, (s, part) in enumerate(zip(shots, parts), 1):
            if part:
                src, p0, p1 = part; d = p1 - p0
            else:
                src, p0, d = None, 0.0, len(s["line"].split()) / WPS + 0.6
            clip = os.path.join(screens, s["clip"]) if s.get("clip") else None
            if clip and not os.path.exists(clip):
                clip = None
            kind = "screen" if (s["kind"] == "screen" and clip) else "face"
            note = "" if not (s["kind"] == "screen" and not clip) else "  (screen clip missing, used face)"
            out = os.path.join(tmp, f"seg{i:02d}.mp4")
            cmd = ["ffmpeg", "-y", "-v", "error"]
            if src:
                cmd += ["-ss", f"{p0:.3f}", "-t", f"{d:.3f}", "-i", src]
            else:
                cmd += ["-f", "lavfi", "-t", f"{d:.3f}", "-i", f"color=c=0x1d2a24:s={W}x{H}:r={FPS}",
                        "-f", "lavfi", "-t", f"{d:.3f}", "-i", "anullsrc=r=48000:cl=mono"]
            aidx = "0:a" if src else "1:a"
            if kind == "screen":
                cd = duration(clip)
                speed = min(1.6, max(1.0, cd / d))
                skip = max(0.0, cd - d * speed - 0.1)  # too long even at 1.6x: drop the start, keep the result
                hold = max(0.0, d - (cd - skip) / speed) + 0.2
                cmd += ["-ss", f"{skip:.3f}", "-i", clip]
                ci = 1 if src else 2
                sv = f"[{ci}:v]setpts=PTS/{speed:.4f},fps={FPS},scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=white,tpad=stop_mode=clone:stop_duration={hold:.3f},trim=duration={d:.3f},setpts=PTS-STARTPTS[s]"
                if src:
                    ph = round(PIP_W * 9 / 16 / 2) * 2
                    fc = (f"{sv};[0:v]{FACE_VF},scale={PIP_W}:{ph},pad={PIP_W + 8}:{ph + 8}:4:4:color=white[f];"
                          f"[s][f]overlay=W-w-22:28:shortest=1,format=yuv420p[v]")
                else:
                    fc = f"{sv};[s]format=yuv420p[v]"
                desc = f"screen {s['clip']} x{speed:.2f}" + (f" from {skip:.1f}s" if skip else "")
            else:
                if src:
                    base = f"[0:v]{FACE_VF}"
                else:
                    txt = s["line"][:60].replace(":", r"\:").replace("'", "")
                    base = f"[0:v]drawtext=fontfile='{font()}':text='FACE {i}':fontsize=64:fontcolor=white:x=(w-tw)/2:y=(h-th)/2"
                lt = s.get("lower_third")
                if lt:
                    l1, l2 = (x.replace(":", r"\:").replace("'", "’") for x in lt)
                    base += (f",drawbox=x=72:y=64:w=560:h=124:color=black@0.55:t=fill:enable='between(t,0.3,{min(d, 5.0):.2f})'"
                             f",drawtext=fontfile='{font(True)}':text='{l1}':fontsize=46:fontcolor=white:x=100:y=82:enable='between(t,0.3,{min(d, 5.0):.2f})'"
                             f",drawtext=fontfile='{font()}':text='{l2}':fontsize=30:fontcolor=white@0.85:x=100:y=140:enable='between(t,0.3,{min(d, 5.0):.2f})'")
                fc = base + ",format=yuv420p[v]"
                desc = "face"
            cmd += ["-filter_complex", fc, "-map", "[v]", "-map", aidx,
                    "-af", f"highpass=f=80,apad,atrim=0:{d:.3f},aresample=48000", "-ac", "1", "-t", f"{d:.3f}",
                    "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-c:a", "aac", "-b:a", "160k", out]
            run(cmd)
            segs.append(out)
            pieces = chunks(s["line"]); words = sum(len(p.split()) for p in pieces)
            ct, talk = t + 0.15, max(0.5, d - 0.4)
            for p in pieces:
                pd = talk * len(p.split()) / words
                srt.append((ct, ct + pd, p)); ct += pd
            report.append(f"{i:02d} {s['kind']:6} {d:5.1f}s  {desc}{note}")
            t += d
        limit = cfg.get("limit_seconds", 120)
        speed = 1.0
        if t > limit - 2:  # a little over: play it slightly faster (at most 10%), voice pitch kept
            speed = min(1.10, t / (limit - 2))
            srt = [(a0 / speed, a1 / speed, x) for a0, a1, x in srt]
            report.append(f"over the limit: whole video played at {speed:.3f}x")
            t = t / speed
        lst = os.path.join(tmp, "list.txt")
        open(lst, "w").write("".join(f"file '{p}'\n" for p in segs))
        srt_path = os.path.join(HERE, "captions.srt")
        with open(srt_path, "w") as f:
            for k, (s0, s1, txt) in enumerate(srt, 1):
                f.write(f"{k}\n{srt_time(s0)} --> {srt_time(s1)}\n{txt}\n\n")
        joined = os.path.join(tmp, "joined.mp4")
        run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", joined])
        vf, af = [], "loudnorm=I=-16:TP=-1.5:LRA=11"
        chain = [f"setpts=PTS/{speed:.4f}"] if speed > 1 else []
        if speed > 1:
            af = f"atempo={speed:.4f}," + af
        if not a.no_burn:
            shutil.copy(srt_path, os.path.join(tmp, "c.srt"))
            style = "FontName=Inter,FontSize=11,Bold=1,PrimaryColour=&H00FFFFFF,OutlineColour=&H99000000,BorderStyle=3,Outline=3,Shadow=0,MarginV=18"
            chain.append(f"subtitles=c.srt:force_style='{style}'")
        if chain:
            vf = ["-vf", ",".join(chain)]
        run(["ffmpeg", "-y", "-v", "error", "-i", joined, *vf, "-af", af,
             "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
             "-movflags", "+faststart", out_path], cwd=tmp)
        print("\n".join(report))
        print(f"total {t:.1f} s ({int(t // 60)}:{int(t % 60):02d}) -> {out_path}")
        if t < cfg.get("min_seconds", 0):
            print(f"WARNING: {t:.0f} s is under the {cfg['min_seconds']} s minimum.")
        if t >= cfg.get("limit_seconds", 120):
            print(f"WARNING: {t:.0f} s is at or over the {cfg.get('limit_seconds', 120)} s limit.")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
