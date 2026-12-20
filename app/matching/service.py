"""Prototype for a single clean line. See PROTOCOL.md for the production contract."""
import json
from .engine import Engine


def handle(state, request, archive, staged):
    path = state / "day.json"
    day = json.loads(path.read_bytes()) if path.exists() else {"version":0, "records":[]}
    if request["op"] != "read":
        if request["base"] != day["version"]:
            return {"error":"conflict", "version":day["version"]}
        if archive is not None:
            raise NotImplementedError("import")
        day["records"].extend(request["records"])
        day["version"] += 1

    engine = Engine()
    stream = []
    for record in day["records"]:
        if record["kind"] != "ORDER":
            continue
        start = len(engine.trades)
        engine.process(record["event"])
        for part, fill in enumerate(engine.trades[start:], 1):
            stream.append(dict(offset=len(stream)+1, action="ADD", slot=record["seq"],
                               part=part, **vars(fill)))
    snapshot = engine.snapshot()
    view = dict(version=day["version"], through=len(day["records"]), sealed=0,
                held=[], acked=0, tail=len(stream), book=snapshot["book"],
                pending_stops=snapshot["pending_stops"], settled=dict(count=0,qty=0,notional=0))
    if request["op"] == "read":
        return dict(**view,entries=stream[:request["limit"]])
    staged()
    path.write_text(json.dumps(day))
    return dict(**view, stale=[])
