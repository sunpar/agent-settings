import subprocess
import sys
from pathlib import Path

RENDER = Path(__file__).resolve().parent.parent / "render"


def test_render_writes_name():
    out = subprocess.run(
        [sys.executable, str(RENDER), "demo"], capture_output=True, text=True, check=True
    )
    assert out.stdout == 'name = "demo"\n'


def test_render_rejects_missing_name():
    out = subprocess.run([sys.executable, str(RENDER)], capture_output=True, text=True)
    assert out.returncode != 0
