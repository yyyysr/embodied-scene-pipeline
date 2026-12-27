import numpy as np


def vec(values):
    return " ".join(f"{float(v):.12g}" for v in values)


def obj(path, mesh, uv=None, normals=None):
    path.parent.mkdir(exist_ok=True, parents=True)
    v, f = mesh
    with path.open("w") as stream:
        np.savetxt(stream, v, fmt="v %.12g %.12g %.12g")
        # Share equal values independently, preserving hard edges and UV seams.
        fields = [f + 1]
        token = "%d"
        if uv is not None:
            values, indices = np.unique(uv.reshape(-1, 2), axis=0, return_inverse=True)
            np.savetxt(stream, values, fmt="vt %.9g %.9g")
            fields.append(indices.reshape(f.shape) + 1)
            token += "/%d"
        if normals is not None:
            values, indices = np.unique(normals.reshape(-1, 3), axis=0, return_inverse=True)
            np.savetxt(stream, values, fmt="vn %.9g %.9g %.9g")
            fields.append(indices.reshape(f.shape) + 1)
            token += "//%d" if uv is None else "/%d"
        rows = np.stack(fields, axis=2).reshape(-1, 3 * len(fields))
        np.savetxt(stream, rows, fmt="f " + " ".join([token] * 3))
