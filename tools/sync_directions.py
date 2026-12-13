"""Refresh the shared catalogue from the public RTU MIREA admissions guide."""
import json
import re
from pathlib import Path
from urllib.request import urlopen

CONTRACTS = Path(__file__).resolve().parents[1] / "src/mirea_career/contracts"
GUIDE = "https://priem.mirea.ru/lk/api/directions"
LEVELS = {1: "undergraduate", 3: "masters", 4: "postgraduate"}


def directions(level):
    page = 1
    seen = set()
    while True:
        url = f"{GUIDE}?page={page}&per_page=50&sort=code&education_level_id%5B%5D={level}"
        with urlopen(url, timeout=20) as response:
            batch = json.load(response)
        meta = batch["meta"]
        if meta["current_page"] != page or not batch["data"]:
            raise ValueError(f"Unexpected page {page} for level {level}")
        for row in batch["data"]:
            seen.add(row["id"])
            yield row["direction"]
        if page == meta["last_page"]:
            if len(seen) != meta["total"]:
                raise ValueError(f"Incomplete guide for level {level}")
            break
        page += 1


def build():
    options = json.loads((CONTRACTS / "options.json").read_text(encoding="utf-8"))
    institutes = set(options["institutes"]) - {"ПИШ"}  # Historical records only.
    catalogue = {}
    for level, key in LEVELS.items():
        by_unit = {}
        for entry in directions(level):
            if entry["location_id"] != 1:  # Moscow campus only
                continue
            unit = entry["formative_unit"]["abbreviation"]
            if unit.startswith("ИТХТ "):
                unit = "ИТХТ"
            code = entry["code"]
            title = " ".join(entry["program"].split())
            pattern = r"\d\.\d{1,2}\.\d{1,2}" if level == 4 else r"\d{2}\.\d{2}\.\d{2}"
            label = f"{code} {title}"
            if not re.fullmatch(pattern, code) or not title or len(label) > 160:
                raise ValueError(f"Review direction {code} in the guide")
            by_unit.setdefault(unit, set()).add(label)
        expected = {"Аспирантура"} if level == 4 else institutes
        if by_unit.keys() != expected:
            raise ValueError(f"Check institute list for {key}: {by_unit.keys() ^ expected}")
        catalogue[key] = {name: sorted(values) for name, values in sorted(by_unit.items())}
    return catalogue


if __name__ == "__main__":
    result = build()
    path = CONTRACTS / "directions.json"
    content = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if not path.exists() or path.read_text(encoding="utf-8") != content:
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(content, encoding="utf-8")
        tmp.replace(path)
    for level, groups in result.items():
        print(level, len(set().union(*groups.values())))
