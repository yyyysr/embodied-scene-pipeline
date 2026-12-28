"""Balance tabletop softboxes on the task plane, or apply explicit USD settings."""

from math import isfinite, pi

from pxr import Gf, Sdf, UsdLux

from embodied_scene.config import load_yaml


def number(value, signed=False):
    if type(value) not in (float, int) or not isfinite(value) or (not signed and value < 0):
        raise ValueError(f"Invalid USD light setting: {value!r}")
    return value


def reference_point(scene):
    points = [
        Gf.Vec3d(*o["position"])
        for o in scene.get("objects", [])
        if o.get("role") == "task" and "position" in o
    ]
    return sum(points, Gf.Vec3d(0)) / max(1, len(points))


def incident(light, point):
    # Approximate the projected solid angle by an equal-area disk. This is
    # a preview calibration, not a visibility or photometric simulation.
    matrix = light.ComputeLocalToWorldTransform(0)
    ray = matrix.ExtractTranslation() - point
    area = (
        light.GetWidthAttr().Get()
        * light.GetHeightAttr().Get()
        * Gf.Cross(
            matrix.TransformDir(Gf.Vec3d(1, 0, 0)), matrix.TransformDir(Gf.Vec3d(0, 1, 0))
        ).GetLength()
    )
    if not area or not ray.GetLength():
        return 0
    direction = ray.GetNormalized()
    facing = matrix.TransformDir(Gf.Vec3d(0, 0, 1)).GetNormalized()
    gain = light.GetIntensityAttr().Get() * 2 ** light.GetExposureAttr().Get()
    color = light.GetColorAttr().Get()
    gain *= sum(a * b for a, b in zip(color, (0.2126, 0.7152, 0.0722)))
    if not light.GetNormalizeAttr().Get():
        gain *= area
    return gain * max(0, direction * facing) * max(0, direction[2]) / (ray * ray + area / pi)


def configure_environment(stage, path, scene=None, world=None):
    scene = scene or {}
    config = load_yaml(path) if path.is_file() else {}
    usd = config.get("usd", {})
    mode = usd.get("mode", "auto")
    if mode == "native":
        return {"mode": mode}
    if mode not in ("auto", "manual"):
        raise ValueError("Expected usd.mode auto, manual or native")
    spec = usd.get("environment")
    local = usd.get("local", {})
    if isinstance(local, str):  # Older specs use this as a prose description.
        local = {}
    if not isinstance(local, dict) or local.keys() - {"intensity_scale"}:
        raise ValueError("Expected usd.local.intensity_scale")
    lights = [UsdLux.LightAPI(p) for p in stage.Traverse() if p.HasAPI(UsdLux.LightAPI)]
    domes = [UsdLux.DomeLight(l.GetPrim()) for l in lights if l.GetPrim().IsA(UsdLux.DomeLight)]
    lamps = [l for l in lights if not l.GetPrim().IsA(UsdLux.DomeLight)]
    if len(domes) > 1 and spec is not None:
        raise ValueError("Resolve multiple environment domes before lighting mapping")
    gain = local.get("intensity_scale")
    auto = (
        mode == "auto"
        and scene.get("environment") == "tabletop"
        and lamps
        and all(l.GetPrim().IsA(UsdLux.RectLight) for l in lamps)
        and len(domes) <= 1
        and (world or spec or not any(d.GetTextureFileAttr().Get() for d in domes))
    )
    if auto:
        point = reference_point(scene)
        direct = sum(incident(UsdLux.RectLight(l.GetPrim()), point) for l in lamps)
        if direct > 1e-6:
            if spec is None:
                ambient = config.get("blender_preview", {}).get("world")
                if ambient is not None or not world:
                    spec = {"intensity": 1000 * number(0.15 if ambient is None else ambient)}
                else:
                    spec = {"intensity": 1000 * number(world["strength"]), "color": world["color"]}
            # Neutral dome-equivalent budget. Explicit HDR/exposure choices
            # take precedence even if they exceed the nominal preview budget.
            ambient = number(spec["intensity"]) * 2 ** number(spec.get("exposure", 0), True)
            ambient *= sum(
                a * b for a, b in zip(spec.get("color", [1, 1, 1]), (0.2126, 0.7152, 0.0722))
            )
            if gain is None:
                gain = pi * max(150, 1000 - ambient) / direct
    if spec is not None:
        if spec.get("type", "DomeLight") != "DomeLight" or spec.get("texture") is not None:
            raise ValueError("Automatic lighting mapping requires an untextured DomeLight")
        dome = domes[0] if domes else UsdLux.DomeLight.Define(stage, "/World/Environment")
        dome.CreateColorAttr(tuple(spec.get("color", [1, 1, 1])))
        dome.CreateIntensityAttr(number(spec["intensity"]))
        dome.CreateExposureAttr(number(spec.get("exposure", 0), True))
        dome.CreateEnableColorTemperatureAttr(spec.get("enable_color_temperature", False))
        dome.CreateTextureFileAttr(Sdf.AssetPath(""))
    overrides = dict(usd.get("lights", {}))
    gain = number(1 if gain is None else gain)
    for light in lamps:
        p = light.GetPrim()
        name = p.GetParent().GetName() if p.GetName().endswith("_geometry") else p.GetName()
        values = overrides.pop(name, {})
        if not isinstance(values, dict) or values.keys() - {"intensity", "exposure"}:
            raise ValueError(f"Invalid USD light overrides: {name}")
        if gain != 1 or "intensity" in values:
            attr = light.GetIntensityAttr()
            attr.Set(number(values.get("intensity", attr.Get() * gain)))
        if "exposure" in values:
            light.GetExposureAttr().Set(number(values["exposure"], True))
    if overrides:
        raise ValueError(f"Unknown USD lights: {sorted(overrides)}")
    return {"mode": mode, "intensity_scale": gain}
