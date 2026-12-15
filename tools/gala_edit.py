"""Edit the deterministic app recording with the offline camera flight. Windows, FFmpeg with drawtext."""
import os
from pathlib import Path
import shutil
import subprocess

folder = Path("reference/gala")
ff = os.environ.get("FFMPEG", "ffmpeg")
for name in ("segoeui", "segoeuib"):
    shutil.copyfile(Path(os.environ["WINDIR"]) / "Fonts" / (name + ".ttf"), folder / (name + ".ttf"))


def card(start, end, eyebrow, title, width, top=806):
    """Keep the picture visible above the title-safe lower third."""
    when = f":enable='between(t,{start},{end})'"
    return ",".join([
        f"drawbox=x=92:y={top}:w={width}:h=164:color=0x102433@0.94:t=fill" + when,
        f"drawbox=x=92:y={top}:w=8:h=164:color=0x31d3c3:t=fill" + when,
        f"drawtext=fontfile=reference/gala/segoeuib.ttf:fontsize=28:fontcolor=0x69e5da:x=135:y={top+32}:text='{eyebrow}'" + when,
        f"drawtext=fontfile=reference/gala/segoeuib.ttf:fontsize=48:fontcolor=white:x=133:y={top+74}:text='{title}'" + when,
    ])


def section(source, start, length, overlays, label, last=False):
    chain = [f"trim=start_frame={start*60}:end_frame={(start+length)*60}",
             "setpts=PTS-STARTPTS", "setsar=1", "fps=60", "format=yuv420p", *overlays,
             "fade=in:s=0:n=14:color=0x14202b",
             f"fade=out:s={length*60-(42 if last else 13)}:n={41 if last else 12}:color=0x14202b"]
    return f"[{source}:v]" + ",".join(chain) + f"[{label}]"


filters = [
    section(0, 0, 12, [
        card(0, 5.35, "WASL    /    EL-NARGES     •     NEW CAIRO", "How do you get to the monorail?", 880),
        card(5.7, 12, "SOUTH 90TH STREET    /    3D RECONSTRUCTION", "The crossing shown here is a concept.", 990),
    ], "open"),
    section(1, 0, 46, [], "app"),
    section(2, 22, 18, [
        card(.25, 5.75, "NARGES    /    MODELLED IMPACT", "About 138 fewer cars each day", 840),
        card(6, 11.65, "FIRST TEST    /    THREE MONTHS", "Run three vans at peak hours.", 800),
        card(12, 18, "WASL    /    THE NEXT DECISION", "Count new riders before expanding.", 940),
    ], "end", True),
    "[open][app][end]concat=n=3:v=1:a=0[out]",
]
flight = "web/media/gala_flythrough.mp4"
args = [ff, "-v", "error", "-y", "-filter_complex_threads", "2"]
for src in (flight, folder / "app.mp4", flight):
    args += ["-threads", "2", "-i", str(src)]
subprocess.run(args + ["-filter_complex", ";".join(filters), "-map", "[out]", "-an", "-c:v", "libx264",
                       "-pix_fmt", "yuv420p", "-threads", "3", "-preset", "veryfast", "-crf", "17",
                       "-maxrate", "9300k", "-bufsize", "13000k", "-g", "120",
                       "-movflags", "+faststart", "web/media/WASL_gala.mp4"], check=True)
