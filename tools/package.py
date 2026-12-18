"""Create a deterministic single-folder install ZIP from a Git tree."""

import argparse
from hashlib import sha256
import io
from pathlib import Path
import re
import subprocess
import tarfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
ALLOWED = re.compile(
    r"multisim/(?:SKILL\.md|agents/openai\.yaml|assets/examples/[a-z_]+\.mai|"
    r"references/[a-z-]+\.md|scripts/[a-z_0-9]+\.py|scripts/codec/"
    r"(?:blast\.[ch]|bridge\.c|dcl\.dll|(?:im|ex)plode\.c|pklib\.h|StormLib-LICENSE\.txt))"
)


def package(tree, target):
    data = subprocess.check_output(
        ["git", "archive", "--format=tar", tree + ":skills", "multisim"], cwd=ROOT
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as src, ZipFile(target, "w") as dest:
        for item in sorted(src.getmembers(), key=lambda x: x.name):
            if item.isdir():
                continue
            if not item.isfile() or not ALLOWED.fullmatch(item.name):
                raise ValueError("Unexpected file " + item.name)
            entry = ZipInfo(item.name, (2025, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            dest.writestr(
                entry, src.extractfile(item).read(), ZIP_DEFLATED, compresslevel=9
            )
    with ZipFile(target) as z:
        if z.testzip() or "multisim/SKILL.md" not in z.namelist():
            raise ValueError("Invalid package")
    digest = sha256(target.read_bytes()).hexdigest()
    target.with_suffix(".zip.sha256").write_text(
        f"{digest}  {target.name}\n", encoding="ascii", newline="\n"
    )
    print(digest, target)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("zip", type=Path)
    cli.add_argument("--tree", default="HEAD")
    args = cli.parse_args()
    package(args.tree, args.zip)
