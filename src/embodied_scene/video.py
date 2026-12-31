"""Local video inspection. Frame numbers start at zero and images use OpenCV BGR."""

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass(frozen=True)
class VideoInfo:
    width: int
    height: int
    fps: float
    frame_count: int

    @property
    def duration_s(self) -> float:
        return self.frame_count / self.fps


@contextmanager
def _open(path: Path):
    video = cv2.VideoCapture(str(path))
    try:
        if not video.isOpened():
            raise ValueError(f"Cannot open video: {path}")
        yield video
    finally:
        video.release()


def probe_video(path: Path) -> VideoInfo:
    """Read stream metadata. Duration is approximate for variable frame rates."""
    with _open(path) as video:
        info = VideoInfo(
            int(video.get(cv2.CAP_PROP_FRAME_WIDTH)),
            int(video.get(cv2.CAP_PROP_FRAME_HEIGHT)),
            video.get(cv2.CAP_PROP_FPS),
            int(video.get(cv2.CAP_PROP_FRAME_COUNT)),
        )
    if min(info.width, info.height, info.frame_count) <= 0 or not 0 < info.fps < float("inf"):
        raise ValueError(f"Invalid video metadata: {path}")
    return info


def _frames(path: Path, indices: Iterable[int]) -> Iterator[tuple[int, np.ndarray]]:
    with _open(path) as video:
        previous = -1
        for index in indices:
            if index != previous + 1 and not video.set(cv2.CAP_PROP_POS_FRAMES, index):
                raise ValueError(f"Cannot seek to frame {index} in {path}")
            ok, image = video.read()
            if not ok:
                raise ValueError(f"Cannot decode frame {index} in {path}")
            yield index, image
            previous = index


def sample_frames(path: Path, count: int) -> Iterator[tuple[int, np.ndarray]]:
    """Yield evenly spaced frames, or the middle frame for a single sample."""
    total = probe_video(path).frame_count
    if type(count) is not int or not 1 <= count <= total:
        raise ValueError(f"Expected a sample count from 1 to {total}")
    indices = [total // 2] if count == 1 else np.linspace(0, total - 1, count, dtype=int).tolist()
    yield from _frames(path, indices)


def _gray(image: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def sharpness_score(image: np.ndarray) -> float:
    """Laplacian variance. Compare similar views at the same resolution."""
    return float(cv2.Laplacian(_gray(image), cv2.CV_64F).var())


def frame_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Compare grayscale thumbnails. Identical thumbnails score 1."""
    def thumbnail(image):
        return cv2.resize(_gray(image), (64, 48), interpolation=cv2.INTER_AREA)

    return 1 - float(cv2.absdiff(thumbnail(a), thumbnail(b)).mean()) / 255


def extract_frames(path: Path, indices: Iterable[int], output_dir: Path) -> list[Path]:
    """Write selected PNGs in chronological order without replacing existing files."""
    selected = list(indices)
    if not selected:
        return []
    total = probe_video(path).frame_count
    if any(type(i) is not int or not 0 <= i < total for i in selected):
        raise ValueError(f"Expected frame numbers from 0 to {total - 1}")
    outputs = {i: output_dir / f"frame_{i:06d}.png" for i in sorted(set(selected))}
    for target in outputs.values():
        if target.exists():
            raise FileExistsError(target)
    output_dir.mkdir(parents=True, exist_ok=True)
    for index, image in _frames(path, outputs):
        ok, data = cv2.imencode(".png", image)
        if not ok:
            raise ValueError(f"Cannot encode frame {index}")
        with outputs[index].open("xb") as stream:
            stream.write(data)
    return list(outputs.values())
