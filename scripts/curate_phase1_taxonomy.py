"""Build a pinned, local-only Phase 1 taxonomy selection from reviewed ZIPs."""

import argparse
import csv
from collections import defaultdict
from hashlib import sha256
from io import TextIOWrapper
import json
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def _rows(archive: ZipFile, name: str, fields: set[str]):
    with archive.open(name) as data:
        reader = csv.DictReader(TextIOWrapper(data, encoding="utf-8-sig", newline=""))
        if not fields.issubset(reader.fieldnames or []):
            raise ValueError(f"missing columns in {name}: {sorted(fields - set(reader.fieldnames or []))}")
        for index, row in enumerate(reader, 1):
            yield index, row


def _archive(entry: dict) -> ZipFile:
    path = Path(entry["local_archive"])
    if not path.is_absolute():
        path = ROOT / path
    with path.open("rb") as data:
        if sha256(data.read()).hexdigest() != entry["sha256"]:
            raise ValueError(f"{entry['source']} archive checksum mismatch")
    return ZipFile(path)


def _esco(archive: ZipFile, groups: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    wanted = {item["occupation_uri"]: item for item in groups}
    if len(wanted) != len(groups):
        raise ValueError("duplicate selected ESCO occupation")
    occupations = {}
    for index, row in _rows(archive, "occupations_en.csv",
                            {"conceptUri", "preferredLabel", "iscoGroup", "status"}):
        uri = row["conceptUri"]
        if uri not in wanted:
            continue
        if uri in occupations or row["preferredLabel"] != wanted[uri]["label"] or row["status"] != "released":
            raise ValueError(f"ESCO occupation changed: {uri}")
        occupations[uri] = {
            "source": "ESCO", "external_id": uri,
            "label": row["preferredLabel"], "role": wanted[uri]["role"],
            "isco_group": row["iscoGroup"], "source_file": "occupations_en.csv",
            "source_record": index,
        }
    if missing := wanted.keys() - occupations.keys():
        raise ValueError(f"missing ESCO occupation: {sorted(missing)}")

    links = defaultdict(list)
    for index, row in _rows(archive, "occupationSkillRelations_en.csv",
                            {"occupationUri", "skillUri", "relationType"}):
        if row["occupationUri"] in wanted:
            if row["relationType"] not in {"essential", "optional"}:
                raise ValueError(f"unrecognized ESCO relation: {row['relationType']}")
            links[row["skillUri"]].append({
                "occupation_uri": row["occupationUri"],
                "relation_type": row["relationType"],
                "source_file": "occupationSkillRelations_en.csv",
                "source_record": index,
            })

    skills_by_id = defaultdict(list)
    for index, row in _rows(archive, "skills_en.csv",
                            {"conceptUri", "preferredLabel", "status", "modifiedDate", "skillType"}):
        if row["conceptUri"] in links:
            skills_by_id[row["conceptUri"]].append((index, row))
    if missing := links.keys() - skills_by_id.keys():
        raise ValueError(f"missing ESCO skill: {sorted(missing)[:5]}")

    skills, anomalies = [], []
    for uri in sorted(links):
        versions = skills_by_id[uri]
        if any(row["status"] != "released" or
               row["preferredLabel"] != versions[0][1]["preferredLabel"] or
               row["skillType"] != versions[0][1]["skillType"] for _, row in versions):
            raise ValueError(f"conflicting ESCO skill identity: {uri}")
        latest = max(versions, key=lambda entry: (entry[1]["modifiedDate"], entry[0]))[1]
        records = [index for index, _ in versions]
        skills.append({
            "source": "ESCO", "entity_type": "skill", "external_id": uri,
            "preferred_label": latest["preferredLabel"],
            "skill_type": latest["skillType"],
            "modified_date": latest["modifiedDate"],
            "source_file": "skills_en.csv", "source_records": records,
            "occupation_links": sorted(links[uri], key=lambda link: (link["occupation_uri"], link["source_record"])),
        })
        if len(versions) > 1:
            anomalies.append({
                "source": "ESCO", "external_id": uri,
                "reason": "duplicate_uri_in_source", "source_records": records,
            })
        if not latest["skillType"]:
            anomalies.append({
                "source": "ESCO", "external_id": uri,
                "reason": "missing_upstream_skill_type", "source_records": records,
            })
    return sorted(occupations.values(), key=lambda item: item["external_id"]), skills, anomalies


def _onet(archive: ZipFile, occupation_codes: list[str],
          element_ids: list[str]) -> tuple[list[dict], list[dict], dict]:
    wanted_codes, wanted_ids = set(occupation_codes), set(element_ids)
    if len(wanted_codes) != len(occupation_codes) or len(wanted_ids) != len(element_ids):
        raise ValueError("duplicate selected O*NET identity")
    occupations = {}
    prefix = "db_31_1_csv/"
    for index, row in _rows(archive, prefix + "occupation_data.csv",
                            {"O*NET-SOC Code", "Title"}):
        code = row["O*NET-SOC Code"]
        if code in wanted_codes:
            if code in occupations:
                raise ValueError(f"duplicate O*NET occupation: {code}")
            occupations[code] = {
                "source": "O*NET", "external_id": code, "label": row["Title"],
                "source_file": prefix + "occupation_data.csv", "source_record": index,
            }
    if missing := wanted_codes - occupations.keys():
        raise ValueError(f"missing O*NET occupation: {sorted(missing)}")
    entries = defaultdict(list)
    quality_filters = {"onet_not_relevant_rows": 0, "onet_low_precision_rows": 0}
    for filename in ("essential_skills.csv", "transferable_skills.csv"):
        name = prefix + filename
        for index, row in _rows(archive, name,
                                {"O*NET-SOC Code", "Element ID", "Element Name", "Scale ID",
                                 "Not Relevant", "Recommend Suppress"}):
            if row["O*NET-SOC Code"] in wanted_codes and row["Element ID"] in wanted_ids:
                if (row["Not Relevant"] not in {"", "N", "Y"}
                        or row["Recommend Suppress"] not in {"", "N", "Y"}):
                    raise ValueError(f"unknown O*NET rating quality flag in {name}")
                if row["Not Relevant"] == "Y":
                    quality_filters["onet_not_relevant_rows"] += 1
                    continue
                if row["Recommend Suppress"] == "Y":
                    quality_filters["onet_low_precision_rows"] += 1
                    continue
                entries[row["Element ID"]].append((row["Element Name"], {
                    "occupation_code": row["O*NET-SOC Code"], "source_file": name,
                    "source_record": index, "scale_id": row["Scale ID"],
                }))
    if missing := wanted_ids - entries.keys():
        raise ValueError(f"missing O*NET skill element: {sorted(missing)}")
    skills = []
    for element_id in sorted(entries):
        if len({label for label, _ in entries[element_id]}) != 1:
            raise ValueError(f"conflicting O*NET element label: {element_id}")
        skills.append({
            "source": "O*NET", "entity_type": "skill", "external_id": element_id,
            "preferred_label": entries[element_id][0][0],
            "occupation_links": [link for _, link in entries[element_id]],
        })
    return sorted(occupations.values(), key=lambda item: item["external_id"]), skills, quality_filters


def _mapping_candidates(selection: dict, groups: list[dict],
                        onet_occupations: list[dict]) -> list[dict]:
    esco_ids = {group["external_id"] for group in groups}
    onet_codes = {occupation["external_id"] for occupation in onet_occupations}
    candidates = []
    seen = set()
    for item in selection.get("mapping_candidates", []):
        pair = (item["esco_occupation_uri"], item["onet_occupation_code"])
        if (pair[0] not in esco_ids or pair[1] not in onet_codes or pair in seen
                or item["basis"] != "similar_occupation_label"):
            raise ValueError(f"invalid mapping candidate: {pair}")
        seen.add(pair)
        candidates.append({
            "entity_type": "occupation",
            "esco_occupation_uri": pair[0],
            "onet_occupation_code": pair[1],
            "basis": item["basis"],
            "review_status": "needs_review",
        })
    return sorted(candidates, key=lambda item: (
        item["esco_occupation_uri"], item["onet_occupation_code"]))


def build_snapshot(manifest_path: Path, selection_path: Path, output_path: Path) -> dict:
    """Validate pinned sources, select by external identity and write deterministic JSON.

    The output is local-only; neither source is joined to the other by label.
    """
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    selection = json.loads(Path(selection_path).read_text(encoding="utf-8"))
    sources = {entry["source"]: entry for entry in manifest["archives"]}
    if set(sources) != {"ESCO", "O*NET"} or selection["selection_version"] != 1:
        raise ValueError("unsupported source or selection version")
    with _archive(sources["ESCO"]) as esco, _archive(sources["O*NET"]) as onet:
        groups, esco_skills, anomalies = _esco(esco, selection["groups"])
        onet_occupations, onet_skills, quality_filters = _onet(
            onet, selection["onet_occupations"], selection["onet_element_ids"]
        )
    result = {
        "format_version": 1,
        "source_releases": [
            {"source": source, "release": sources[source]["release"],
             "archive_sha256": sources[source]["sha256"],
             "rights_basis": sources[source]["rights_basis"]}
            for source in ("ESCO", "O*NET")
        ],
        "selection_criteria": {
            "group_type": "project_curated_esco_occupation_roles_not_isco_groups",
            "esco": "Only pinned released occupation URIs and their essential/optional linked skill URIs.",
            "onet": "Only pinned SOC occupations and essential/transferable skill Element IDs; exclude ratings marked Not Relevant=Y or Recommend Suppress=Y.",
        },
        "groups": groups,
        "supplemental_onet_occupations": onet_occupations,
        "skills": sorted(esco_skills + onet_skills,
                         key=lambda item: (item["source"], item["external_id"])),
        "cross_source_mapping": {
            "status": "unreviewed",
            "candidates": _mapping_candidates(selection, groups, onet_occupations),
        },
        "quality_filters": quality_filters,
        "source_anomalies": anomalies,
    }
    output = Path(output_path)
    serialized = json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    if output.exists() and output.read_text(encoding="utf-8") != serialized:
        raise FileExistsError(f"refusing to overwrite different curated output: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(serialized, encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=ROOT / "data/manifests/taxonomy-sources.json")
    parser.add_argument("--selection", type=Path, default=ROOT / "data/manifests/phase1-selection.json")
    parser.add_argument("--output", type=Path, default=ROOT / "data/processed/phase1-taxonomy.json")
    args = parser.parse_args()
    snapshot = build_snapshot(args.manifest, args.selection, args.output)
    print(f"{len(snapshot['groups'])} project role groups, {len(snapshot['skills'])} source-distinct skills")
