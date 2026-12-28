"""Build only allowlisted source and hash-locked Linux wheels, without Docker."""

import os
import re
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build/phase3"
SRC = ROOT / "src/invoice_agent"


def archive(path, files):
    with ZipFile(path, "w") as output:
        for name, source in sorted(files.items()):
            data = source.read_bytes()
            parts = name.lower().split("/")
            if any(
                p in {".aws", ".git", ".env", "credentials"} or p.startswith(".env.")
                for p in parts
            ):
                raise ValueError("Forbidden file in package")
            if re.search(
                rb"(?m)^-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----\r?\n[A-Za-z0-9+/]{32}",
                data,
            ):
                raise ValueError("Private key in package")
            if data.startswith(b"\x7fELF"):
                if (
                    data[4:6] != b"\x02\x01"
                    or struct.unpack_from("<H", data, 18)[0] != 183
                ):
                    raise ValueError(f"Not ARM64 ELF: {name}")
            elif name.endswith((".so", ".dll", ".dylib", ".pyd", ".exe")):
                raise ValueError(f"Unexpected native format: {name}")
            info = ZipInfo(name)
            info.external_attr = 0o100644 << 16
            output.writestr(info, data, compress_type=ZIP_DEFLATED)
    with ZipFile(path) as z:
        if (
            z.testzip()
            or sum(i.file_size for i in z.infolist()) > 750_000_000
            or path.stat().st_size > 250_000_000
        ):
            raise ValueError("Invalid or oversized archive")
    print(path.name, path.stat().st_size, "bytes", flush=True)


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        requirements = work / "requirements.txt"
        with requirements.open("wb") as dest:
            subprocess.run(
                [
                    "uv",
                    "export",
                    "--locked",
                    "--no-default-groups",
                    "--no-emit-project",
                    "--format",
                    "requirements.txt",
                ],
                cwd=ROOT,
                stdout=dest,
                check=True,
            )
        wheels = work / "packages"
        subprocess.run(
            [
                "uv",
                "pip",
                "install",
                "--target",
                str(wheels),
                "--python-version",
                "3.12",
                "--python-platform",
                "aarch64-manylinux_2_28",
                "--only-binary",
                ":all:",
                "--require-hashes",
                "--no-deps",
                "-r",
                str(requirements),
            ],
            check=True,
            cwd=ROOT,
        )
        files = {}
        for file in wheels.rglob("*"):
            if file.is_file():
                rel = file.relative_to(wheels)
                if (
                    rel.parts[0].lower() in {"bin", "scripts"}
                    or "__pycache__" in rel.parts
                    or file.suffix == ".pyc"
                ):
                    continue
                files[rel.as_posix()] = file
        for name in ("__init__", "events", "gateway", "policy", "runtime"):
            files[f"invoice_agent/{name}.py"] = SRC / f"{name}.py"
        files["main.py"] = ROOT / "infra/main.py"
        archive(work / "runtime.zip", files)
        for action in ("lookup", "draft"):
            sources = {
                f"invoice_agent/{n}.py": SRC / f"{n}.py"
                for n in ("__init__", "events", "service", "handlers")
            }
            archive(work / f"{action}.zip", sources)
        for name in ("runtime", "lookup", "draft"):
            staged = OUT / f"{name}.tmp"
            shutil.copyfile(work / f"{name}.zip", staged)
            os.replace(staged, OUT / f"{name}.zip")


if __name__ == "__main__":
    build()
