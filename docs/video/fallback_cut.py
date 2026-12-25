"""Fallback cut with no voice: text cards for the FACE lines, screen clips with
captions for the SCREEN lines. Only for the case where no face take exists
before the deadline. Usage: python3 docs/video/fallback_cut.py [out.mp4]"""

import json, os, subprocess, sys, tempfile, textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = next((f for f in ["/usr/share/fonts/opentype/inter/Inter-SemiBold.otf",
                         "/usr/share/fonts/truetype/inter/Inter-SemiBold.ttf",
                         "/Library/Fonts/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf"]
             if os.path.exists(f)), None)
shots = json.load(open(os.path.join(HERE, "shots.json"), encoding="utf-8"))["shots"]
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "pehredar-fallback.mp4")
tmp = tempfile.mkdtemp()


def dur_of(path):
    r = subprocess.run(["ffmpeg", "-i", path], capture_output=True, text=True).stderr
    h, m, s = r.split("Duration: ")[1].split(",")[0].split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def esc(p):
    return p.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


parts = []
for i, s in enumerate(shots, 1):
    words = len(s["line"].split())
    d = max(3.0, words / 150 * 60 + 0.8)
    seg = os.path.join(tmp, f"s{i:02d}.mp4")
    if s["kind"] == "face":
        txt = os.path.join(tmp, f"t{i}.txt")
        open(txt, "w", encoding="utf-8").write("\n".join(textwrap.wrap(s["line"], 34)))
        vf = (f"drawtext=fontfile='{esc(FONT)}':textfile='{esc(txt)}':fontcolor=white:fontsize=64:"
              f"line_spacing=18:x=(w-text_w)/2:y=(h-text_h)/2")
        if s.get("lower_third"):
            vf += (f",drawtext=fontfile='{esc(FONT)}':text='{esc(s['lower_third'][0])}  ·  {esc(s['lower_third'][1])}':"
                   f"fontcolor=0x9aa1b2:fontsize=34:x=(w-text_w)/2:y=h-160")
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c=0x0f1115:s=1920x1080:r=30:d={d}",
               "-vf", vf, "-pix_fmt", "yuv420p", "-c:v", "libx264", seg]
    else:
        clip = os.path.join(HERE, "screens", s["clip"])
        cd = dur_of(clip)
        speed = min(max(cd / d, 1.0), 1.6)
        lines = textwrap.wrap(s["line"], 70)
        chunks = [lines[k:k + 2] for k in range(0, len(lines), 2)]
        total = sum(len(" ".join(c)) for c in chunks)
        vf = (f"setpts=PTS/{speed},tpad=stop_mode=clone:stop_duration={d},trim=duration={d},"
              f"drawbox=x=0:y=ih-150:w=iw:h=150:color=black@0.72:t=fill")
        t0 = 0.0
        for k, c in enumerate(chunks):
            t1 = d if k == len(chunks) - 1 else t0 + d * len(" ".join(c)) / total
            txt = os.path.join(tmp, f"c{i}_{k}.txt")
            open(txt, "w", encoding="utf-8").write("\n".join(c))
            vf += (f",drawtext=fontfile='{esc(FONT)}':textfile='{esc(txt)}':fontcolor=white:fontsize=38:line_spacing=10:"
                   f"x=(w-text_w)/2:y=h-128:enable='between(t,{t0:.2f},{t1:.2f})'")
            t0 = t1
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", clip, "-vf", vf, "-an", "-r", "30",
               "-pix_fmt", "yuv420p", "-c:v", "libx264", seg]
    subprocess.run(cmd, check=True)
    parts.append(seg)
    print(f"{i:02d} {s['kind']:6s} {d:5.1f}s")

lst = os.path.join(tmp, "list.txt")
open(lst, "w").write("".join(f"file '{p}'\n" for p in parts))
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-shortest",
                "-c:v", "copy", "-c:a", "aac", out], check=True)
print("total", round(dur_of(out), 1), "s ->", out)
