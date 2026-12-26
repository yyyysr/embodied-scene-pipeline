import numpy as np


def vec(values):
    return " ".join(f"{float(v):.12g}" for v in values)


def obj(path, mesh, uv=None):
    path.parent.mkdir(exist_ok=True, parents=True)
    v, f = mesh
    with path.open("w") as stream:
        np.savetxt(stream, v, fmt="v %.12g %.12g %.12g")
        if uv is None:
            np.savetxt(stream, f + 1, fmt="f %d %d %d")
        else:
            np.savetxt(stream, uv.reshape(-1, 2), fmt="vt %.9g %.9g")
            indices = np.arange(f.size).reshape(f.shape) + 1
            np.savetxt(
                stream, np.stack((f + 1, indices), axis=2).reshape(-1, 6), fmt="f %d/%d %d/%d %d/%d"
            )
