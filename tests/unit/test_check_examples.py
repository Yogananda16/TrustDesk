"""The example checker stops with a rebuild hint when the app runs older code."""

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).parents[2] / "scripts" / "check_examples.py"


def _load_script():
    spec = importlib.util.spec_from_file_location("check_examples", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_an_older_server_stops_the_check_with_a_rebuild_hint():
    script = _load_script()

    class Reply:
        def __init__(self, body):
            self.status_code, self._body = 200, body

        def json(self):
            return self._body

        def raise_for_status(self):
            return self

    class OldServer:
        def get(self, path):
            return Reply({"people": [{"staff_id": 4, "label": "Daniel", "role": "gift_officer"}]})

        def post(self, path, **kwargs):
            return Reply({"token": "t"} if path == "/auth/dev-login" else {"status": "refused"})

    lines = []
    assert script.check(OldServer(), quick=True, out=lines.append) == []
    assert lines == [script.OLD_SERVER]
