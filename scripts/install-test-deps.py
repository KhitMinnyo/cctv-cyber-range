#!/usr/bin/env python3
"""Install test dependencies for the invoking Python, including ONVIF data files."""
import importlib.metadata
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / ".test-deps"


def main():
    subprocess.run([
        sys.executable, "-m", "pip", "install", "--upgrade", "--target", str(TARGET),
        "-r", str(ROOT / "backend/requirements-dev.txt"),
    ], check=True)
    distributions = importlib.metadata.distributions(path=[str(TARGET)])
    version = next(d.version for d in distributions if d.metadata["Name"].lower().replace("_", "-") == "onvif-zeep")
    # onvif-zeep ships WSDL as wheel data rather than package resources. Some
    # pip --target installations omit it, so preserve the wheel's bundled data.
    with tempfile.TemporaryDirectory(prefix="onvif-wheel-", dir=TARGET) as directory:
        subprocess.run([
            sys.executable, "-m", "pip", "wheel", "--no-deps", "--wheel-dir", directory,
            f"onvif-zeep=={version}",
        ], check=True)
        with ZipFile(next(Path(directory).glob("*.whl"))) as wheel:
            for name in wheel.namelist():
                parts = Path(name).parts
                if "wsdl" not in parts or name.endswith("/"):
                    continue
                relative = Path(*parts[parts.index("wsdl"):])
                if ".." in relative.parts:
                    raise ValueError(f"Invalid WSDL archive path: {name}")
                destination = TARGET / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                with wheel.open(name) as source, destination.open("wb") as output:
                    shutil.copyfileobj(source, output)
    if not (TARGET / "wsdl/devicemgmt.wsdl").is_file():
        raise RuntimeError("onvif-zeep wheel did not include devicemgmt.wsdl")
    print("Test dependencies ready. Run: python3 -m pytest")


if __name__ == "__main__":
    main()
