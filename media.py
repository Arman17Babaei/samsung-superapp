"""Generate deterministic, original stereo test clips (no external media)."""
import shutil
import subprocess
from pathlib import Path

NASA_URL = "https://assets.science.nasa.gov/content/dam/science/cds/svs/a010000/a010900/a010930/evol_moon_sidebyside_appletv.m4v"
NASA_PAGE = "https://science.nasa.gov/svs/evolution-of-the-moon/"

CLIPS = {
    "2d": None,
    "sbs": "[0:v]split=2[a][b];[a]crop=1280:720:0:0,scale=640:720,setsar=1[l];[b]crop=1280:720:16:0,scale=640:720,setsar=1[r];[l][r]hstack=inputs=2[v]",
    "tab": "[0:v]split=2[a][b];[a]crop=1280:720:0:0,scale=1280:360,setsar=1[l];[b]crop=1280:720:16:0,scale=1280:360,setsar=1[r];[l][r]vstack=inputs=2[v]",
}
CLIPS["sbs-tagged"] = CLIPS["sbs"]
CLIPS["tab-tagged"] = CLIPS["tab"]


def generate_media(folder, duration=20):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    ffmpeg = shutil.which("ffmpeg")
    for name, graph in CLIPS.items():
        output = folder / (name + ".mp4")
        if output.is_file() and output.stat().st_size > 0:
            continue
        if not ffmpeg:
            raise RuntimeError("FFmpeg required: sudo apt install ffmpeg (or install FFmpeg for Windows/macOS)")
        temp = output.with_suffix(".tmp.mp4")
        cmd = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error",
               "-y", "-f", "lavfi", "-i", "testsrc2=size=1296x720:rate=25",
               "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
               "-t", str(duration)]
        if graph:
            cmd += ["-filter_complex_threads", "1", "-filter_complex", graph, "-map", "[v]"]
        else:
            cmd += ["-vf", "crop=1280:720:8:0,setsar=1", "-map", "0:v"]
        if name.endswith("-tagged"):
            cmd += ["-x264-params", "frame-packing=" + ("3" if name.startswith("sbs") else "4")]
        cmd += ["-map", "1:a", "-c:v", "libx264", "-threads", "2", "-preset", "veryfast",
                "-profile:v", "main", "-level:v", "3.1", "-pix_fmt", "yuv420p",
                "-crf", "23", "-maxrate", "4M", "-bufsize", "8M", "-g", "25",
                "-c:a", "aac", "-ac", "2", "-b:a", "96k",
                "-movflags", "+faststart", str(temp)]
        print("Generating", output.name, flush=True)
        try:
            subprocess.run(cmd, check=True)
            temp.replace(output)
        finally:
            if temp.exists():
                temp.unlink()
