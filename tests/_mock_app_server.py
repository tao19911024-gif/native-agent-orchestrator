"""Standalone mock stdio JSON-RPC app-server for worker lifecycle & recovery tests."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

DEFAULT_SID = "00000000-0000-0000-0000-000000000001"
SCRIPT_PATH = Path(__file__).resolve()

# Retained compatibility snippet for the 12 sibling test modules that still
# import `SERVER` from `test_owned_goal_recovery` and apply substring `.replace()`
# patches. Removal condition: delete once those 12 sibling modules migrate to
# `mock_app_server_argv(...)`.
LEGACY_SERVER_SCRIPT = '''import sys,json,time
sid="00000000-0000-0000-0000-000000000001"
def send(row): print(json.dumps(row),flush=True)
for line in sys.stdin:
 r=json.loads(line); m=r.get('method'); i=r.get('id')
 if i is None: continue
 result={}
 if m in ('thread/start','thread/resume'): result={'thread':{'id':sid}}
 if m=='model/list': result={'data':[]}
 if m=='turn/start': result={'turn':{'id':'fixture-turn','status':'inProgress'}}
 send({'id':i,'result':result})
 if m=='turn/start':
  if HANG: time.sleep(60)
  from pathlib import Path
  Path('candidate.txt').write_text('worker updated candidate')
  send({'method':'item/completed','params':{'threadId':sid,'turnId':'fixture-turn','item':{'id':'final','type':'agentMessage','text':'worker complete'}}})
  send({'method':'turn/completed','params':{'threadId':sid,'turn':{'id':'fixture-turn','status':'completed','items':[],'error':None}}})
'''


def mock_app_server_argv(
    *,
    sid: str = DEFAULT_SID,
    hang: bool = False,
    quota_error: bool = False,
    commit_candidate: bool = False,
) -> list[str]:
    argv = [sys.executable, "-u", str(SCRIPT_PATH), "--sid", sid]
    if hang:
        argv.append("--hang")
    if quota_error:
        argv.append("--quota-error")
    if commit_candidate:
        argv.append("--commit-candidate")
    return argv


def _send(row: dict) -> None:
    print(json.dumps(row), flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sid", default=DEFAULT_SID)
    parser.add_argument("--hang", action="store_true")
    parser.add_argument("--quota-error", action="store_true")
    parser.add_argument("--commit-candidate", action="store_true")
    args = parser.parse_args(argv)

    for line in sys.stdin:
        request = json.loads(line)
        method = request.get("method")
        req_id = request.get("id")
        if req_id is None:
            continue
        result: dict = {}
        if method in ("thread/start", "thread/resume"):
            result = {"thread": {"id": args.sid}}
        elif method == "model/list":
            result = {"data": []}
        elif method == "turn/start":
            result = {"turn": {"id": "fixture-turn", "status": "inProgress"}}
        _send({"id": req_id, "result": result})

        if method == "turn/start":
            if args.hang:
                time.sleep(60)
            Path("candidate.txt").write_text("worker updated candidate", encoding="utf-8")
            if args.commit_candidate:
                subprocess.run(["git", "add", "candidate.txt"], check=True)
                subprocess.run(["git", "commit", "-qm", "worker result"], check=True)
            _send(
                {
                    "method": "item/completed",
                    "params": {
                        "threadId": args.sid,
                        "turnId": "fixture-turn",
                        "item": {
                            "id": "final",
                            "type": "agentMessage",
                            "text": "worker complete",
                        },
                    },
                }
            )
            turn_payload = (
                {
                    "id": "fixture-turn",
                    "status": "failed",
                    "items": [],
                    "error": {
                        "message": "fixture quota",
                        "codexErrorInfo": "usageLimitExceeded",
                    },
                }
                if args.quota_error
                else {
                    "id": "fixture-turn",
                    "status": "completed",
                    "items": [],
                    "error": None,
                }
            )
            _send(
                {
                    "method": "turn/completed",
                    "params": {"threadId": args.sid, "turn": turn_payload},
                }
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
