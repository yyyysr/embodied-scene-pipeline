"""Approximate Blender lighting in MuJoCo's viewer at scene assembly time."""

from math import isfinite
from xml.etree.ElementTree import SubElement as add

import numpy as np

from embodied_scene.assets import frame
from embodied_scene.config import load_yaml

from .geometry import vec


def strength(value):
    if type(value) not in (int, float) or not isfinite(value) or not 0 <= value <= 1:
        raise ValueError(f"Expected MJCF light strength in [0, 1], got {value!r}")
    return value


def configure_lights(doc, world, nodes, path):
    spec = load_yaml(path).get("mjcf", {}) if path.is_file() else {}
    lights = {k: n for k, n in nodes.items() if n["type"] == "LIGHT"}
    if not lights and not spec:
        return
    if not isinstance(spec, dict) or spec.keys() - {"ambient", "lights"}:
        raise ValueError("Expected mjcf.ambient and/or mjcf.lights in lighting.yaml")
    overrides = spec.get("lights", {})
    if not isinstance(overrides, dict) or overrides.keys() - lights.keys():
        raise ValueError("mjcf.lights must map exported light names to settings")
    ambient = strength(spec.get("ambient", 0.30))
    add(
        add(doc, "visual"),
        "headlight",
        ambient=vec([ambient] * 3),
        diffuse="0 0 0",
        specular="0 0 0",
    )

    # Preserve power ratios while limiting both peak and aggregate diffuse gain.
    powers = {k: max(0, n["energy"]) for k, n in lights.items()}
    peak = max(powers.values(), default=0)
    scale = min(0.65 / peak, 1.16 / sum(powers.values())) if peak else 0
    gains = {}
    for name, power in powers.items():
        cfg = overrides.get(name, {})
        if not isinstance(cfg, dict) or cfg.keys() - {"diffuse", "specular", "castshadow"}:
            raise ValueError(f"Invalid MJCF light settings for {name}")
        gains[name] = strength(cfg.get("diffuse", power * scale))
    key = max(gains, key=gains.get, default=None)
    for name, node in lights.items():
        cfg = overrides.get(name, {})
        diffuse = gains[name]
        specular = strength(cfg.get("specular", diffuse * (0.25 if name == key else 0.15)))
        shadow = cfg.get("castshadow", name == key and diffuse > 0)
        if not isinstance(shadow, bool):
            raise TypeError(f"Expected boolean castshadow for {name}")
        matrix = frame(node["world"])
        color = np.asarray(node["color"])
        kind = node["light_type"]
        # Wide shadow cones cause self-shadowing on tabletops near the light.
        if kind == "AREA" and shadow:
            kind = "SUN"
        cone = {"cutoff": "90", "exponent": "0"} if kind == "AREA" else {}
        add(
            world,
            "light",
            name=name,
            pos=vec(matrix[:3, 3]),
            dir=vec(-matrix[:3, 2]),
            type={"SUN": "directional", "POINT": "point"}.get(kind, "spot"),
            diffuse=vec(color * diffuse),
            specular=vec(color * specular),
            castshadow=str(shadow).lower(),
            **cone,
        )
