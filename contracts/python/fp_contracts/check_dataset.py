"""Check a dataset against the training-data format (docs/architecture.md section 11).

    python -m fp_contracts.check_dataset DATASET_DIR [--draw OUT_DIR]

Exits 1 and lists the problems if any are found.
"""

import math
from pathlib import Path

from pydantic import ValidationError

from fp_contracts.dataset import Episode, EpisodeCamera, LabelLine, Manifest

MIN_VISIBLE_FRAC = 0.05  # section 11: people below this are left out
MAX_SPEED_MPS = 10.0  # faster than any running person: the pid probably belongs to two people


def check_dataset(root: Path) -> list[str]:
    """Return human-readable problems, each prefixed with the file it concerns. Empty = valid."""
    root = Path(root)
    problems: list[str] = []
    manifest = _load(root / "manifest.json", Manifest, problems, root)
    if manifest is None:
        return problems

    folders = {p.name: p for p in sorted((root / "episodes").glob("*")) if p.is_dir()}
    listed = {ep for ids in manifest.splits.values() for ep in ids}
    for name in sorted(set(folders) - listed):
        problems.append(f"episodes/{name}: not listed in manifest splits")
    for name in sorted(listed - set(folders)):
        problems.append(f"manifest.json: split episode {name} has no folder")

    for name, ep_dir in folders.items():
        episode = _load(ep_dir / "episode.json", Episode, problems, root)
        if episode is None:
            continue
        if episode.episode_id != name:
            problems.append(f"{_rel(ep_dir / 'episode.json', root)}: episode_id is {episode.episode_id}")
        for cam in episode.cameras:
            problems += _check_camera(ep_dir / "cams" / cam.sensor_id, cam, episode, root)
    return problems


def _check_camera(cam_dir: Path, cam: EpisodeCamera, episode: Episode, root: Path) -> list[str]:
    problems: list[str] = []
    labels = cam_dir / "labels.jsonl"
    where = _rel(labels, root)
    if not labels.exists():
        return [f"{where}: missing"]

    lines: list[LabelLine] = []
    for n, raw in enumerate(labels.read_text(encoding="utf-8").splitlines(), 1):
        try:
            line = LabelLine.model_validate_json(raw)
        except ValidationError as e:
            problems.append(f"{where}:{n}: {_first_error(e)}")
            continue
        lines.append(line)
        found = _check_people(line, cam) + _check_timing(line, episode, cam)
        problems += [f"{where}:{n}: {p}" for p in found]
    problems += [f"{where}:{n}: {p}" for n, p in _check_tracks(lines)]

    if episode.kind == "clip":
        want = round(episode.duration_s * episode.fps)
        if len(lines) != want:
            problems.append(f"{where}: {len(lines)} label lines, duration_s {episode.duration_s} "
                            f"at {episode.fps} fps means {want}")

    problems += _check_images(cam_dir, cam, lines, root)
    return problems


def _check_people(line: LabelLine, cam: EpisodeCamera) -> list[str]:
    w, h = cam.width, cam.height

    def inside(u: float, v: float) -> bool:
        return 0.0 <= u <= w and 0.0 <= v <= h

    problems: list[str] = []
    for p in line.people:
        x1, y1, x2, y2 = p.bbox
        if not (0.0 <= x1 < x2 <= w and 0.0 <= y1 < y2 <= h):
            problems.append(f"pid {p.pid}: bbox {list(p.bbox)} not inside {w}x{h}")
        if p.visible_frac < MIN_VISIBLE_FRAC:
            problems.append(f"pid {p.pid}: visible_frac {p.visible_frac} < {MIN_VISIBLE_FRAC} (should be left out)")
        for i, (u, v, vis) in enumerate(p.kp or []):
            if vis == 0 and inside(u, v):
                problems.append(f"pid {p.pid}: kp {i} has vis 0 but lies inside the image")
            elif vis != 0 and not inside(u, v):
                problems.append(f"pid {p.pid}: kp {i} has vis {vis} but lies outside the image")
    return problems


def _check_timing(line: LabelLine, episode: Episode, cam: EpisodeCamera) -> list[str]:
    if episode.kind != "clip":
        return []
    problems: list[str] = []
    expected_t = round(line.frame_idx / episode.fps, 6)
    if abs(line.t - expected_t) > 0.5 / episode.fps:
        problems.append(f"t {line.t} but frame_idx {line.frame_idx} at {episode.fps} fps means {expected_t}")
    every = cam.image_every or episode.image_every
    image_due = line.frame_idx % every == 0
    if line.has_image and not image_due:
        problems.append(f"has_image true but image_every {every} "
                        f"puts no image on frame {line.frame_idx}")
    elif image_due and not line.has_image:
        problems.append(f"has_image false but image_every {every} "
                        f"puts an image on frame {line.frame_idx}")
    return problems


def _check_tracks(lines: list[LabelLine]) -> list[tuple[int, str]]:
    """(1-based line number, problem) for people whose ground position jumps impossibly."""
    last_seen: dict[int, tuple[float, tuple[float, float]]] = {}
    problems: list[tuple[int, str]] = []
    for n, line in enumerate(lines, 1):
        for p in line.people:
            if p.pid in last_seen:
                t0, g0 = last_seen[p.pid]
                dt = line.t - t0
                dist = math.dist(g0, p.ground)
                if dt > 0 and dist / dt > MAX_SPEED_MPS:
                    problems.append((n, f"pid {p.pid} moved {dist:.1f} m in {dt:.1f} s "
                                        f"(> {MAX_SPEED_MPS:g} m/s): two people share a pid?"))
            last_seen[p.pid] = (line.t, p.ground)
    return problems


def _check_images(cam_dir: Path, cam: EpisodeCamera, lines: list[LabelLine], root: Path) -> list[str]:
    problems: list[str] = []
    frames = cam_dir / "frames"
    expected = {f"{line.frame_idx:06d}.jpg" for line in lines if line.has_image}
    labelled = {f"{line.frame_idx:06d}.jpg" for line in lines}
    present = {p.name for p in frames.glob("*.jpg")}
    for name in sorted(expected - present):
        problems.append(f"{_rel(frames / name, root)}: missing (has_image is true)")
    for name in sorted((present & labelled) - expected):
        problems.append(f"{_rel(frames / name, root)}: unexpected (has_image is false)")
    for name in sorted(present - labelled):
        problems.append(f"{_rel(frames / name, root)}: no label line for this frame")
    for name in sorted(expected & present):
        size = _image_size(frames / name)
        if size != (cam.width, cam.height):
            problems.append(f"{_rel(frames / name, root)}: size {size[0]}x{size[1]}, "
                            f"camera says {cam.width}x{cam.height}")
    return problems


def _image_size(path: Path) -> tuple[int, int]:
    from PIL import Image  # optional dependency: pip install -e "contracts/python[viz]"

    with Image.open(path) as img:
        return img.size


# COCO-17 limbs, 0-based keypoint indices
COCO_SKELETON = [(15, 13), (13, 11), (16, 14), (14, 12), (11, 12), (5, 11), (6, 12), (5, 6), (5, 7),
                 (6, 8), (7, 9), (8, 10), (1, 2), (0, 1), (0, 2), (1, 3), (2, 4), (3, 5), (4, 6)]


def draw_dataset(root: Path, out: Path) -> int:
    """Draw boxes, pids and skeletons over every frame that has an image. Returns frames drawn."""
    from PIL import Image, ImageDraw  # optional dependency: pip install -e "contracts/python[viz]"

    root, out, drawn = Path(root), Path(out), 0
    for ep_dir in sorted((root / "episodes").glob("*")):
        episode = Episode.model_validate_json((ep_dir / "episode.json").read_text(encoding="utf-8"))
        for cam in episode.cameras:
            cam_dir = ep_dir / "cams" / cam.sensor_id
            dest = out / ep_dir.name / cam.sensor_id
            dest.mkdir(parents=True, exist_ok=True)
            for raw in (cam_dir / "labels.jsonl").read_text(encoding="utf-8").splitlines():
                line = LabelLine.model_validate_json(raw)
                frame = cam_dir / "frames" / f"{line.frame_idx:06d}.jpg"
                if not line.has_image or not frame.exists():
                    continue
                with Image.open(frame) as src:
                    img = src.convert("RGB")
                draw = ImageDraw.Draw(img)
                for p in line.people:
                    draw.rectangle(p.bbox, outline=(0, 255, 0), width=1)
                    draw.text((p.bbox[0], max(0.0, p.bbox[1] - 10)), str(p.pid), fill=(0, 255, 0))
                    kp = p.kp or []
                    for a, b in COCO_SKELETON if kp else []:
                        if kp[a][2] and kp[b][2]:
                            draw.line([kp[a][:2], kp[b][:2]], fill=(255, 140, 0), width=1)
                    for u, v, vis in kp:
                        if vis:
                            color = (255, 0, 0) if vis == 2 else (255, 255, 0)
                            draw.ellipse([u - 1.5, v - 1.5, u + 1.5, v + 1.5], fill=color)
                img.save(dest / f"{line.frame_idx:06d}.png")
                drawn += 1
    return drawn


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Check a dataset against docs/architecture.md section 11.")
    parser.add_argument("dataset", type=Path, help="folder that holds manifest.json")
    parser.add_argument("--draw", type=Path, metavar="OUT_DIR", help="also draw labels over the frames")
    args = parser.parse_args(argv)

    problems = check_dataset(args.dataset)
    for p in problems:
        print(p)
    print(f"{len(problems)} problem(s)" if problems else "OK: no problems")
    if args.draw:
        print(f"drew {draw_dataset(args.dataset, args.draw)} frame(s) into {args.draw}")
    return 1 if problems else 0


def _load(path: Path, model, problems: list[str], root: Path):
    try:
        return model.model_validate_json(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        problems.append(f"{_rel(path, root)}: missing")
    except ValidationError as e:
        problems.append(f"{_rel(path, root)}: {_first_error(e)}")
    return None


def _first_error(e: ValidationError) -> str:
    err = e.errors()[0]
    where = ".".join(str(p) for p in err["loc"])
    return f"{where}: {err['msg']}" if where else err["msg"]


def _rel(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


if __name__ == "__main__":
    raise SystemExit(main())
