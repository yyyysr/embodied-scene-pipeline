# Select video frames locally

Inspect the video before choosing a frame count. Sample more densely around
turns and doorways. Keep overlap between views and skip near-duplicates.

```python
from pathlib import Path
from embodied_scene.video import (
    extract_frames, frame_similarity, probe_video, sample_frames, sharpness_score,
)

video = Path("walkthrough.mp4")
info = probe_video(video)
print(info.width, info.height, info.fps, info.duration_s)
previous = None
for index, image in sample_frames(video, min(24, info.frame_count)):
    similarity = None if previous is None else frame_similarity(previous, image)
    print(index, sharpness_score(image), similarity)
    previous = image
```

Frame numbers start at zero. Samples are BGR images held in memory. Higher
sharpness suggests more detail. Similarity near 1 means the grayscale
thumbnails look alike. Inspect the views before deciding what to keep.

Save only selected frames, for example
`extract_frames(video, [0, 12, 36], Path("build/frames"))` from the workspace.
Existing files are never overwritten. Nothing is uploaded.
