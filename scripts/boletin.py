"""Punto de entrada común del sitio y de las comprobaciones sin API."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile
from core import ROOT, history
from render import build


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("build", "test"))
    parser.add_argument("--output", type=Path, default=ROOT / "build/site")
    parser.add_argument("--browser", action="store_true")
    args = parser.parse_args()
    if args.mode == "build":
        build(history(), args.output)
        if args.browser:
            subprocess.run(["node", "tests/browser.cjs", args.output], check=True, cwd=ROOT)
        return
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=ROOT, check=True)
    sys.path.insert(0, str(ROOT / "tests"))
    from sample import sample
    with tempfile.TemporaryDirectory() as tmp:
        site = Path(tmp) / "privado"
        build([sample(), sample("PM")], site)
        if args.browser:
            subprocess.run(["node", "tests/browser.cjs", site, "--fixture"], check=True, cwd=ROOT)


if __name__ == "__main__":
    main()
