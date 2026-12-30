"""Create a local, provenance-preserving Phase 2 CV/JD annotation draft."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

ROLES = ("AI/LLM Engineer", "Backend Developer", "Data Engineer")
SKILLS = (
    "Python", "Java", "Go", "C++", "C#", ".NET", "JavaScript", "TypeScript",
    "React", "Node.js", "SQL", "PostgreSQL", "Spark", "Airflow", "ETL",
    "LLM", "RAG", "NLP", "Computer Vision", "Machine Learning", "Deep Learning",
    "AI Agents", "Docker", "Kubernetes", "AWS", "Azure", "GCP", "Git",
    "REST API", "FastAPI", "Django", "TensorFlow", "PyTorch",
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ocr_pdf(path: Path) -> str:
    with tempfile.TemporaryDirectory(prefix="phase2-ocr-") as tmp:
        image = Path(tmp) / "page.png"
        subprocess.run(
            ["sips", "-s", "format", "png", str(path), "--out", str(image)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        result = subprocess.run(
            ["tesseract", str(image), "stdout"],
            check=True, capture_output=True, text=True,
        )
        return result.stdout


def role_for(text: str) -> str:
    value = text.lower()
    scores = {
        "AI/LLM Engineer": sum(value.count(k) for k in ("llm", "rag", "machine learning", "deep learning", "computer vision", "ai agent", "nlp")),
        "Backend Developer": sum(value.count(k) for k in ("backend", "api", "rest", "microservice", "django", "fastapi", "spring", "node.js")),
        "Data Engineer": sum(value.count(k) for k in ("data engineer", "etl", "elt", "data warehouse", "data lake", "airflow", "spark", "pipeline")),
    }
    return max(scores, key=scores.get) if max(scores.values()) else "unclassified"


def skill_mentions(text: str, source: str) -> list[dict]:
    lines = text.splitlines()
    result = []
    for skill in SKILLS:
        pattern = re.compile(rf"(?<!\w){re.escape(skill)}(?!\w)", re.IGNORECASE)
        for line_no, line in enumerate(lines, 1):
            match = pattern.search(line)
            if match:
                result.append({
                    "text": match.group(0),
                    "start": match.start(),
                    "end": match.end(),
                    "skill_label": skill,
                    "polarity": "positive",
                    "source_refs": [f"{source}:line:{line_no}"],
                    "locator": {"line": line_no},
                })
                break
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cv-dir", type=Path, default=Path("data/private/cv"))
    parser.add_argument("--jd-dir", type=Path, default=Path("data/private/jd_raw/batch-2026-12-28"))
    parser.add_argument("--output", type=Path, default=Path("data/manifests/phase2-annotations-v1.jsonl"))
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    records = []
    cv_manifest = {
        r["path"]: r for r in map(json.loads, Path("data/manifests/phase2-cv-inventory-v1.jsonl").read_text().splitlines())
    }
    jd_manifest = {
        r["path"]: r for r in map(json.loads, Path("data/manifests/phase2-jd-inventory-v1.jsonl").read_text().splitlines())
    }
    for path in sorted(args.cv_dir.glob("*.pdf")):
        text = ocr_pdf(path)
        source = str(path)
        base = cv_manifest[source]
        records.append({
            "case_id": f"phase2-cv-{base['id']}",
            "document_type": "cv",
            "path": source,
            "content_sha256": sha256(path),
            "role": role_for(text),
            "skills": skill_mentions(text, source),
            "profile_id": base["id"],
            "dataset_split": base["dataset_split"],
            "annotation": {"author": "ai_assistant", "reviewer": None, "status": "pending_review"},
            "provenance": {"origin": "project_owner_supplied_local_cv", "rights": base["permission_status"]},
        })
    for path in sorted(args.jd_dir.glob("*.txt")):
        text = path.read_text(encoding="utf-8", errors="replace")
        source = str(path)
        base = jd_manifest[source]
        required = []
        preferred = []
        current = "required"
        for line_no, line in enumerate(text.splitlines(), 1):
            low = line.lower()
            if any(word in low for word in ("preferred", "nice to have", "plus", "bonus", "advantage")):
                current = "preferred"
            elif any(word in low for word in ("required", "must have", "requirements", "qualifications")):
                current = "required"
            for mention in skill_mentions(line, source):
                mention["source_refs"] = [f"{source}:line:{line_no}"]
                mention["locator"] = {"line": line_no}
                (preferred if current == "preferred" else required).append(mention)
        records.append({
            "case_id": f"phase2-jd-{base['id']}",
            "document_type": "jd",
            "path": source,
            "content_sha256": sha256(path),
            "role": base["role_group"],
            "required_skills": required,
            "preferred_skills": preferred,
            "profile_id": base["id"],
            "dataset_split": base["dataset_split"],
            "annotation": {"author": "ai_assistant", "reviewer": None, "status": "pending_review"},
            "provenance": {"origin": "project_owner_supplied_local_jd", "rights": base["permission_status"]},
        })
    args.output.write_text("".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in records))
    print(json.dumps({"records": len(records), "cv": len([r for r in records if r["document_type"] == "cv"]), "jd": len([r for r in records if r["document_type"] == "jd"]), "output": str(args.output)}))


if __name__ == "__main__":
    main()
