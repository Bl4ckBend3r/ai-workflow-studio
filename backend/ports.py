"""Typed block ports. ports.json is shared with the frontend, which mirrors these rules in ports.js."""
import json
from pathlib import Path

SPEC = json.loads(Path(__file__).with_name("ports.json").read_text(encoding="utf-8"))
TYPES = tuple(SPEC["types"])
BLOCKS = SPEC["blocks"]


def compatible(source, target):
    return target in ("any", source) or target in SPEC["converts"].get(source, ())


def inputs(data):
    return BLOCKS[data["kind"]]["in"]


def outputs(data):
    if data["kind"] == "media":
        return [data["assetType"]] if data.get("assetType") else []
    return BLOCKS[data["kind"]]["out"]


def resolve(edge, nodes):
    """Return (source port, target port). Edges saved before typed ports have no handles."""
    outs, ins = outputs(nodes[edge["source"]]), inputs(nodes[edge["target"]])
    source, target = edge.get("sourceHandle"), edge.get("targetHandle")
    for s in [source] if source else outs:
        if s in outs and s != "any":
            for t in [target] if target else ins:
                if t in ins and t in (s, "any"):
                    return s, t
    for s in [source] if source else outs:
        for t in [target] if target else ins:
            if s in outs and t in ins and (s == "any" or compatible(s, t)):
                return s, t
    raise ValueError("Niezgodne porty: " + " → ".join(
        nodes[edge[end]].get("label") or nodes[edge[end]]["kind"] for end in ("source", "target")))


def check(order, edges, nodes):
    """Reject incompatible edges. `nodes` maps ids to data; pass-through blocks forward incoming types."""
    incoming, available = {nid: [] for nid in order}, {}
    for edge in edges:
        incoming[edge["target"]].append((edge["source"], *resolve(edge, nodes)))
    for nid in order:
        carried = set()
        for source, s, t in incoming[nid]:
            types = available[source] if s == "any" else {s} & available[source]
            if not any(compatible(kind, t) for kind in types):
                raise ValueError(f"Niezgodne porty: {nodes[source].get('label') or source} nie dostarcza typu "
                                 f"{t} do bloku {nodes[nid].get('label') or nid}")
            carried |= types
            if t == "any" and "text" in available[source]:
                carried.add("text")
        out = outputs(nodes[nid])
        available[nid] = (carried or {"text"}) if out == ["any"] else set(out)
        if nodes[nid]["kind"] == "edit" and not any(t == "video" for _, _, t in incoming[nid]):
            available[nid].discard("video")
    return incoming
