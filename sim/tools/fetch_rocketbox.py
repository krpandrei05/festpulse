"""Download the Microsoft Rocketbox assets the simulator uses (MIT licence).

The binaries are git-ignored (about 390 MB); their Unity .meta files are committed,
so scenes and materials keep their references after a fresh clone. Run from anywhere:

    python sim/tools/fetch_rocketbox.py

Files are pinned to one commit of the archived upstream repo. Existing files of the
right size are skipped, so the script can be re-run after a network failure.
"""

import shutil
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

REPO = "microsoft/Microsoft-Rocketbox"
COMMIT = "0943055db6ec570bcef9f2c8b41c9e5467c808f9"  # master, archived Oct 2022
DEST = Path(__file__).resolve().parents[1] / "Assets" / "ThirdParty" / "Rocketbox"

TGA_12MB = 12582956
TGA_16MB = 16777260

# avatar folder -> (texture prefix, opacity texture size)
AVATARS = {
    "Female_Party_01": ("f010", TGA_16MB),
    "Female_Party_02": ("f022", TGA_16MB),
    "Female_Adult_01": ("f001", TGA_16MB),
    "Male_Adult_01": ("m002", TGA_16MB),
    "Male_Adult_02": ("m003", TGA_16MB),
    "Male_Adult_03": ("m004", 8388652),
}
TEXTURES = ["body_color", "body_normal", "head_color", "head_normal"]  # plus opacity_color

ANIMATIONS = {
    "all_animations_max_motextr_xy": [
        "m_walk_neutral_01", "m_walk_neutral_02", "f_walk_neutral_01", "f_walk_neutral_02",
    ],
    "all_animations_max_motextr_static": [
        "m_idle_neutral_01", "m_idle_look_around_01", "f_idle_neutral_01", "f_idle_look_around_01",
        "m_dancing_cool", "m_dancing_neutral", "f_dancing_cool", "f_dancing_neutral",
    ],
}


def file_list() -> list[tuple[str, Path, int | None]]:
    """(upstream path, local path, expected size or None)."""
    files: list[tuple[str, Path, int | None]] = [("LICENSE.md", DEST / "LICENSE.md", 1066)]
    for name, (prefix, opacity_size) in AVATARS.items():
        up = f"Assets/Avatars/Adults/{name}"
        local = DEST / "Avatars" / name
        files.append((f"{up}/Export/{name}.fbx", local / f"{name}.fbx", None))
        for tex in TEXTURES:
            files.append((f"{up}/Textures/{prefix}_{tex}.tga", local / "Textures" / f"{prefix}_{tex}.tga", TGA_12MB))
        files.append((f"{up}/Textures/{prefix}_opacity_color.tga",
                      local / "Textures" / f"{prefix}_opacity_color.tga", opacity_size))
    for folder, clips in ANIMATIONS.items():
        for clip in clips:
            files.append((f"Assets/Animations/{folder}/{clip}.max.fbx",
                          DEST / "Animations" / f"{clip}.max.fbx", None))
    return files


def download(upstream: str, local: Path, expected: int | None, attempts: int = 6) -> None:
    url = f"https://raw.githubusercontent.com/{REPO}/{COMMIT}/{urllib.parse.quote(upstream)}"
    local.parent.mkdir(parents=True, exist_ok=True)
    # Partial files live outside Assets/ so Unity never imports a half-written file.
    part = Path(tempfile.gettempdir()) / f"rocketbox-{local.name}.part"
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(url, timeout=60) as resp, open(part, "wb") as out:
                length = resp.headers.get("Content-Length")
                while chunk := resp.read(1 << 20):
                    out.write(chunk)
            size = part.stat().st_size
            want = expected if expected is not None else (int(length) if length else None)
            if want is not None and size != want:
                raise OSError(f"got {size} bytes, expected {want}")
            shutil.move(part, local)
            return
        except OSError as e:  # URLError and timeouts are OSErrors
            wait = min(60, 5 * attempt)
            print(f"  attempt {attempt} failed ({e}); retrying in {wait}s", flush=True)
            time.sleep(wait)
    raise SystemExit(f"giving up on {upstream}")


def main() -> None:
    files = file_list()
    for i, (upstream, local, expected) in enumerate(files, 1):
        if local.exists() and (expected is None or local.stat().st_size == expected):
            print(f"[{i}/{len(files)}] skip {local.relative_to(DEST)}", flush=True)
            continue
        print(f"[{i}/{len(files)}] get  {local.relative_to(DEST)}", flush=True)
        download(upstream, local, expected)
    print("done", flush=True)


if __name__ == "__main__":
    sys.exit(main())
