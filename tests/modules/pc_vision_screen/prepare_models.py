"""Prepare fixed models from the installed SDK or check the local files."""

import argparse
import json
from pathlib import Path
import sys

from ai_robot import check_vision_models, prepare_vision_models


ASSET_DIR = Path(__file__).resolve().parents[3] / "output" / "pc_vision_screen"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args()
    try:
        report = check_vision_models(ASSET_DIR) if options.check else prepare_vision_models(ASSET_DIR)
    except (OSError, ValueError) as error:
        print(f"模型准备失败，{error}", file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if all(item["valid"] for item in report) else 1


if __name__ == "__main__":
    raise SystemExit(main())
