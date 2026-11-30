"""Private plugin process with no public graph, score files, home or model credentials."""

import importlib.util
import json
import sys

spec = importlib.util.spec_from_file_location("registered_plugin", "/plugin.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
request = json.load(sys.stdin)
operation = request["operation"]
allowed = {"initialize", "select_next", "update", "predict_profile", "predict_experiences", "propose_changes"}
if operation not in allowed:
    raise ValueError("Unsupported plugin operation")
plugin = module.Plugin()
hook = getattr(plugin, operation, None)
output = None if hook is None and operation == "propose_changes" else hook(*request["args"])
print(json.dumps(output, ensure_ascii=False))
