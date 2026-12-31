import cv2
import numpy as np
import pytest

from embodied_scene.video import (
    extract_frames,
    frame_similarity,
    probe_video,
    sample_frames,
    sharpness_score,
)


@pytest.fixture
def video(tmp_path):
    path = tmp_path / "video.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 5, (64, 48))
    assert writer.isOpened()
    for i in range(5):
        writer.write(np.full((48, 64, 3), i * 50, dtype=np.uint8))
    writer.release()
    return path


def test_inspect_in_memory(video):
    info = probe_video(video)
    assert (info.width, info.height, info.frame_count, info.duration_s) == (64, 48, 5, 1)
    frames = dict(sample_frames(video, 3))
    assert list(frames) == [0, 2, 4]
    assert frames[2].mean() == pytest.approx(100, abs=2)
    assert list(dict(sample_frames(video, 1))) == [2]
    assert frame_similarity(frames[0], frames[0]) == 1
    assert frame_similarity(frames[0], frames[4]) < 0.3
    edge = frames[0].copy()
    edge[:, 32:] = 255
    assert sharpness_score(edge) > sharpness_score(frames[0])
    assert list(video.parent.iterdir()) == [video]


def test_save_only_selected_frames(video):
    folder = video.parent / "selected"
    for n in (0, 6):
        with pytest.raises(ValueError):
            list(sample_frames(video, n))
    with pytest.raises(ValueError):
        extract_frames(video, [0, 5], folder)
    assert extract_frames(video, [], folder) == []
    assert not folder.exists()
    paths = extract_frames(video, [4, 1, 4], folder)
    assert [p.name for p in paths] == ["frame_000001.png", "frame_000004.png"]
    assert cv2.imread(str(paths[0])).mean() == pytest.approx(50, abs=2)
    with pytest.raises(FileExistsError):
        extract_frames(video, [0, 1], folder)
    assert sorted(folder.iterdir()) == paths
