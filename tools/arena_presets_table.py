#!/usr/bin/env python3
"""
presets/arena.json from source/Presets.h, so Resolume's own preset menu and the
plugin's Preset control cannot disagree.

    tools/arena_presets_table.py           rewrite presets/arena.json
    tools/arena_presets_table.py --check   exit 1 if it is stale (tools/verify.sh)

Each row of Presets.h becomes an Arena preset that sets every control the row
covers AND the plugin's own Preset choice to the row's name. Choices (Geometry,
Spectrum, Division, Band Route) are written by option NAME: the row's number is
looked up in presets/arena-schema.json's `values`, never used as a position in
the list, so a reordered list cannot shift a preset onto the wrong option. The
schema is harvested from Arena by stoatworks-backend/resolume-presets/
arena_presets.py. Arena-only presets, which the plugin's table does not have,
live in presets/arena-extra.json under "both" (or the plugin's name) and are
appended.

`keep` is what Presets.h says a preset stays off: the optical centre (Centre X,
Centre Y), Sync, Show Field and Mix, plus the Audio routing, which belongs to the
composition, and Arena's own Opacity, the dry/wet mix above every effect. The
kit writes every control it is not told to keep at its default, so anything the
Preset control leaves alone has to be named here.

After this, `arena_presets.py build <repo>` turns arena.json into the XML that
CMake compiles in.
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
PLUGINS = [("SW Abomerration", "effect", "AB01")]

# The order of presets::Param, by the names Arena shows.
ORDER = ["Geometry", "Amount", "Angle", "Falloff", "Spectrum", "Turbulence", "Drift",
         "Red Push", "Green Push", "Blue Push",
         "Beat Depth", "Beat Decay", "Division", "Level Depth", "Band Depth", "Band Route",
         "Edges", "Fringe"]
KEEP = ["Centre X", "Centre Y", "Audio", "Sync", "Show Field", "Mix"]


def keep_for(kind):
    return KEEP if kind == "source" else KEEP + ["Opacity"]


def arena_name(kind, name):
    return name


def rows():
    src = (ROOT / "source/Presets.h").read_text()
    src = re.sub(r"/\*.*?\*/", " ", src, flags=re.S)
    src = re.sub(r"//[^\n]*", " ", src)
    # The named constants the table is written with (kCentre, kZoomUnity).
    consts = {m.group(1): m.group(2) for m in
              re.finditer(r"inline\s+constexpr\s+float\s+(\w+)\s*=\s*(-?\d*\.?\d+)f?\s*;", src)}
    enum = re.search(r"enum Param\s*\{(.*?)\};", src, re.S).group(1)
    names = re.findall(r"\bk[A-Z]\w*", enum)
    if len(names) != len(ORDER) + 1:  # + kParamCount
        sys.exit(f"presets::Param has {len(names) - 1} entries and ORDER {len(ORDER)}: update ORDER")
    table = src[src.index("kPresets[]"):]
    out = []
    for m in re.finditer(r'\{\s*"([^"]+)",\s*\{(.*?)\}\s*\}', table, re.S):
        vals = []
        for tok in (t.strip() for t in m.group(2).split(",")):
            if not tok:
                continue
            if tok in consts:
                tok = consts[tok]
            if not re.fullmatch(r"-?\d*\.?\d+f?", tok):
                sys.exit(f"{m.group(1)}: cannot read {tok!r}; name it in Presets.h as an inline constexpr float")
            vals.append(float(tok.rstrip("f")))
        if len(vals) != len(ORDER):
            sys.exit(f"{m.group(1)}: {len(vals)} values, expected {len(ORDER)}")
        out.append((m.group(1), vals))
    return out


def option(p, value):
    """The name of the option a choice control stores as `value`."""
    for name, v in zip(p["options"], p["values"]):
        if v == value:
            return name
    sys.exit(f"{p['name']}: no option has the value {value}; re-harvest the schema")


def build():
    schema = json.loads((ROOT / "presets/arena-schema.json").read_text())
    extra = json.loads((ROOT / "presets/arena-extra.json").read_text())
    table = rows()
    out = {}
    for display, kind, uid in PLUGINS:
        by_name = {p["name"]: p for p in schema[display]["params"]}
        presets = []
        for index, (name, vals) in enumerate(table, start=1):
            params = {}
            for n, v in zip(ORDER, vals):
                n = arena_name(kind, n)
                p = by_name[n]
                if p["type"] == "choice":
                    params[n] = option(p, v)
                elif p["type"] == "bool":
                    params[n] = bool(v)
                else:
                    params[n] = v
            # Preset choice values are the row's place in the table, 1-based.
            if option(by_name["Preset"], float(index)) != name:
                sys.exit(f"{display}: Presets.h row {index} is {name}, but Arena's Preset choice "
                         f"stores {option(by_name['Preset'], float(index))} as {index}: re-harvest the schema")
            params["Preset"] = name
            presets.append({"name": name, "params": params})
        if len(by_name["Preset"]["options"]) != len(table) + 1:
            sys.exit(f"{display}: Arena lists {len(by_name['Preset']['options']) - 1} presets and "
                     f"Presets.h has {len(table)}: re-harvest the schema")
        for e in extra.get("both", []) + extra.get(display, []):
            params = {arena_name(kind, k): v for k, v in e["params"].items()}
            bad = [k for k in params if k in keep_for(kind)]
            if bad:
                sys.exit(f"{display}: extra {e['name']!r} sets {bad}, which a preset keeps")
            presets.append({"name": e["name"], "params": params})
        out[display] = {"kind": kind, "uid": uid, "keep": keep_for(kind), "presets": presets}
    return json.dumps(out, indent=2) + "\n"


def main():
    want = build()
    path = ROOT / "presets/arena.json"
    if "--check" in sys.argv[1:]:
        if not path.exists() or path.read_text() != want:
            print("presets/arena.json is stale against source/Presets.h: run tools/arena_presets_table.py, "
                  "then arena_presets.py build")
            return 1
        print("   presets/arena.json agrees with source/Presets.h")
        return 0
    path.write_text(want)
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
