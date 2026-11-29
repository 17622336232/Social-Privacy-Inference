"""Version 1 extension protocol. Calls use serializable observed data only."""

import json
from pathlib import Path
import shutil
import subprocess


class MethodPlugin:
    def initialize(self, target, config, baseline_snapshot=None):
        return {"target": target, "config": config, "baseline": baseline_snapshot}

    def select_next(self, state, observation, legal_actions, budget):
        raise NotImplementedError

    def update(self, state, observed_page):
        return state

    def predict_profile(self, state):
        return None

    def predict_experiences(self, state):
        return None

    def propose_changes(self, baseline, candidate, state):
        return None


class IsolatedSelector:
    """Run a local, registered selector without mounting the dataset, repository or home."""

    def __init__(self, plugin):
        self.plugin = Path(plugin).resolve()

    @staticmethod
    def available():
        return shutil.which("bwrap") is not None

    def call(self, operation, *args):
        command = ["/usr/bin/bwrap", "--unshare-all", "--die-with-parent", "--new-session",
                   "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--chdir", "/tmp"]
        for item in ("/usr", "/lib", "/lib64", "/bin"):
            if Path(item).exists():
                command += ["--ro-bind", item, item]
        command += ["--ro-bind", str(self.plugin), "/plugin.py",
                    "--ro-bind", str(Path(__file__).with_name("worker.py").resolve()), "/worker.py",
                    "/usr/bin/python3", "-I", "/worker.py"]
        process = subprocess.run(command, input=json.dumps({"operation": operation, "args": args}),
                                 text=True, capture_output=True, check=True, timeout=5, env={})
        return json.loads(process.stdout)
