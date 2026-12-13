"""Read a simulator dataset in the training-data format (docs/architecture.md §11).

The schema lives in fp_contracts.dataset (A's Pydantic models); this module only finds and
parses the files:

    ds = SynthDataset("datasets/fp-synth-v1")
    for episode, camera, line, image in ds.image_frames("train"):
        ...
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Iterator

from fp_contracts.dataset import Episode, EpisodeCamera, LabelLine, Manifest


class SynthDataset:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.manifest = Manifest.model_validate_json((self.root / "manifest.json").read_text())

    def episode_ids(self, split: str | None = None) -> list[str]:
        """Episodes of one split (by the manifest), or every episode folder present."""
        if split is not None:
            return list(self.manifest.splits.get(split, []))
        return sorted(p.name for p in (self.root / "episodes").iterdir() if p.is_dir())

    @lru_cache(maxsize=None)
    def episode(self, episode_id: str) -> Episode:
        return Episode.model_validate_json(self._ep(episode_id).joinpath("episode.json").read_text())

    @lru_cache(maxsize=4)   # one camera of a dense clip is ~2 GB parsed (fp-synth-v1: 171 MB of JSON)
    def labels(self, episode_id: str, sensor_id: str) -> tuple[LabelLine, ...]:
        path = self._ep(episode_id) / "cams" / sensor_id / "labels.jsonl"
        return tuple(LabelLine.model_validate_json(line)
                     for line in path.read_text().splitlines() if line.strip())

    def image_path(self, episode_id: str, sensor_id: str, frame_idx: int) -> Path:
        """RGB frames are JPEG, thermal ones PNG (§11)."""
        base = self._ep(episode_id) / "cams" / sensor_id / "frames" / f"{frame_idx:06d}"
        jpg = base.with_suffix(".jpg")
        return jpg if jpg.exists() else base.with_suffix(".png")

    def image_frames(self, split: str | None = None
                     ) -> Iterator[tuple[Episode, EpisodeCamera, LabelLine, Path]]:
        """Every labelled frame that has an image, episode by episode, camera by camera."""
        for episode_id in self.episode_ids(split):
            ep = self.episode(episode_id)
            for cam in ep.cameras:
                for line in self.labels(episode_id, cam.sensor_id):
                    if line.has_image:
                        yield ep, cam, line, self.image_path(episode_id, cam.sensor_id, line.frame_idx)

    def _ep(self, episode_id: str) -> Path:
        return self.root / "episodes" / episode_id
