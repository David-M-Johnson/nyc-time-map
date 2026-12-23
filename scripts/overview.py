"""Build citywide footprints and publish links between observations."""

from pathlib import Path
import json
from footprints import pack
from repair import repair
from visibility import build as visibility
from perris_dates import apply as date_perris

OUT = Path(__file__).resolve().parents[1] / "public/evidence"


def build():
    date_perris()
    from record_dates import apply as reconcile_dates

    reconcile_dates()
    visibility(repair())
    pack()
    links = [{} for _ in range(64)]
    for line in (OUT.parents[1] / "cache/city/matches.ndjson").read_text().splitlines():
        old, kind, target, how, ratio, stop = json.loads(line)
        links[old % 64][old] = [kind, target, round(ratio * 100)]
    for key, group in enumerate(links):
        (OUT / f"match-{key}.json").write_text(json.dumps(group, separators=(",", ":")))


if __name__ == "__main__":
    build()
