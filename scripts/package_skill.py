#!/usr/bin/env python3
"""
Package the backend skill into a .skill zip file for installation.
Usage: python package_skill.py [output_dir]
"""
import zipfile
import os
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).parent
OUTPUT_DIR = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/mnt/user-data/outputs")

def package_skill():
    output_path = OUTPUT_DIR / "backend.skill"
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for file_path in SKILL_DIR.rglob("*"):
            if file_path.is_file() and "package_skill.py" not in str(file_path):
                arcname = file_path.relative_to(SKILL_DIR.parent)
                zf.write(file_path, arcname)

    print(f"✅ Packaged to: {output_path}")
    print(f"   Size: {output_path.stat().st_size / 1024:.1f} KB")

if __name__ == "__main__":
    package_skill()
