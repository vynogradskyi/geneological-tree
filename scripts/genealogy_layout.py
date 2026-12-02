"""Use exactly the same family-area layout as the browser editor."""
import hashlib
import json
from pathlib import Path
import subprocess

RUNNER_WEB = Path(__file__).resolve().parents[1] / 'web'  # the files layout_runner.cjs runs
LAYOUT_FILES = ('card-metrics.js', 'line-routing.js', 'family-layout.js')


def code_digest(web):
    """sha256 of the layout code in a web/ folder, None when a file is missing."""
    digest = hashlib.sha256()
    for name in LAYOUT_FILES:
        path = Path(web) / name
        if not path.is_file():
            return None
        digest.update(name.encode() + b'\0' + path.read_bytes() + b'\0')
    return digest.hexdigest()


def served_layout_code(root):
    """Digest of the layout code that computed the layout AND that the editor serves from root/web; None if they
    differ (the browser then computes the layout itself)."""
    runner = code_digest(RUNNER_WEB)
    return runner if runner and runner == code_digest(Path(root) / 'web') else None


def create_layout(data, output_dir=None, presentation=None):
    runner=Path(__file__).with_name('layout_runner.cjs')
    request={'data':data,'presentation':presentation} if presentation else data
    result=subprocess.run(['node',str(runner)],input=json.dumps(request,ensure_ascii=False),text=True,capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr.strip() or 'Nie udało się obliczyć układu.')
    return json.loads(result.stdout)
