import numpy as np


def vec(values):
    return " ".join(f"{float(v):.12g}" for v in values)


def obj(path, mesh, uv=None, normals=None):
    path.parent.mkdir(exist_ok=True, parents=True)
    v, f = mesh
    with path.open("w") as stream:
        np.savetxt(stream, v, fmt="v %.12g %.12g %.12g")
        if uv is not None:
            np.savetxt(stream, uv.reshape(-1, 2), fmt="vt %.9g %.9g")
        if normals is not None:
            np.savetxt(stream, normals.reshape(-1, 3), fmt="vn %.9g %.9g %.9g")
        # Per-corner UVs and normals use the same sequential OBJ indices.
        fields = [f + 1]
        token = "%d"
        if uv is not None or normals is not None:
            indices = np.arange(f.size).reshape(f.shape) + 1
            token += "/"
            if uv is not None:
                fields.append(indices)
                token += "%d"
            if normals is not None:
                fields.append(indices)
                token += "/%d"
        rows = np.stack(fields, axis=2).reshape(-1, 3 * len(fields))
        np.savetxt(stream, rows, fmt="f " + " ".join([token] * 3))
