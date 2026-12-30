"""Read-only context for the project's requirements-only checklist command."""

import argparse
import json
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    args = parser.parse_args()
    template = (
        Path(__file__).resolve().parents[1]
        / ".specify/templates/checklist-template.md"
    )
    try:
        content = args.spec.read_text(encoding="utf-8")
        if not content.strip():
            raise ValueError("spec.md must not be empty")
        template_content = template.read_text(encoding="utf-8")
        if not template_content.strip():
            raise ValueError("checklist template must not be empty")
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({
        "FEATURE_SPEC": str(args.spec.resolve()),
        "SPEC_CONTENT": content,
        "TEMPLATE_CONTENT": template_content,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
