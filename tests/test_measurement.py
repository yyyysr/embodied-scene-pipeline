import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from embodied_scene import measurement as m

K = np.array([[800.0, 0, 320], [0, 810.0, 240], [0, 0, 1]])
R = np.diag([1.0, -1.0, -1.0])
D = [0.05, -0.02, 0.001, -0.002, 0]


def test_board_and_manual_corners():
    grid = (np.indices((6, 9)).sum(axis=0) % 2).astype(np.uint8)
    image = np.pad(np.kron(grid, np.ones((40, 40), np.uint8)) * 255, 40, constant_values=255)
    corners = m.detect_checkerboard(image, (8, 5))
    assert corners.shape == (40, 2)
    refined = m.refine_corners(image, corners + 1)
    assert np.allclose(np.sort(refined[:, 0]), np.repeat(79.5 + 40 * np.arange(8), 5), atol=0.1)
    assert m.detect_checkerboard(np.zeros_like(image), (8, 5)) is None
    with pytest.raises(ValueError):
        m.estimate_homography([[0, 0], [0, 1], [0, 2], [0, 3]], corners[:4])


def test_planar_and_pose():
    board = m.checkerboard_points((8, 5), 0.025)
    assert np.allclose(board[8], [0, 0.025, 0])
    cam = m.Camera(K, R, [0, 0, 0.65], D)
    uv = m.project_points(cam, board)
    pose = m.estimate_camera_pose(board, uv, K, D)
    assert np.allclose(pose.center, cam.center, atol=1e-7)
    assert np.allclose(
        pose.blender_matrix_world(),
        [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0.65], [0, 0, 0, 1]],
        atol=1e-7,
    )
    assert np.allclose(m.intersect_plane(pose, uv), board, atol=1e-7)
    small = cam.rescaled(0.5, crop_origin=(50, 30))
    assert np.allclose(m.project_points(small, board), (uv - [50, 30]) * 0.5)
    plain = m.project_points(m.Camera(K, R, cam.t), board)
    h = m.estimate_homography(board[:, :2], plain)
    assert np.allclose(m.measure_on_plane(h, plain), board[:, :2], atol=1e-7)
    with pytest.raises(ValueError, match="behind"):
        m.intersect_plane(cam, uv, 1)


def test_shared_intrinsics():
    board = m.checkerboard_points((10, 7), 0.03)
    views = []
    for i in range(7):
        rotation = Rotation.from_euler("xy", [0.12 * i - 0.35, 0.3 * np.cos(i)]).as_matrix() @ R
        c = m.Camera(K, rotation, [-0.13, 0.1, 0.63 + 0.02 * i], D)
        views.append(m.project_points(c, board))
    with pytest.raises(ValueError, match="diversity"):
        m.calibrate_camera([board] * 3, [views[0]] * 3, (640, 480))
    result = m.calibrate_camera([board] * len(views), views, (640, 480))
    assert np.allclose(result.cameras[0].K, K, atol=0.01)
    assert max(result.view_rms_px) < 0.001


def test_triangulation_and_degenerate_baseline():
    a = m.Camera(K, R, [0, 0, 0.75], D)
    b = m.Camera(K, R, [-0.18, 0, 0.75], D)
    xyz = np.array([[0, 0.01, 0.1], [0.03, 0.05, 0.2]])
    uv = [m.project_points(c, xyz) for c in (a, b)]
    estimates = m.triangulate_points([a, b], uv)
    assert np.allclose([v.xyz for v in estimates], xyz)
    value = m.triangulate_point([a, a, b], [uv[0][1], None, uv[1][1]])
    assert value.valid_views == (0, 2) and value.rms_px < 1e-6 and value.ray_angle_deg > 10
    with pytest.raises(ValueError, match="angle"):
        m.triangulate_point([a, b], [[320, 240], [320.1, 240]])


def test_curve_fit():
    curve = np.array([[0, 0], [1, 0], [1, 0], [1, 1]])
    assert np.allclose(
        m.point_to_polyline_distance([[0.5, 2], [2, 2]], curve), [np.hypot(0.5, 1), np.sqrt(2)]
    )
    result = m.fit_parameters(lambda x: x - [2, 3], [0, 1], loss="soft_l1")
    assert np.allclose(result.x, [2, 3])
