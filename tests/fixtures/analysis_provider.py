"""Offline provider stream for a script-assisted investigation."""
import json, subprocess, sys
from pathlib import Path
packet = json.loads(sys.stdin.buffer.read().rsplit(b'\n\n', 1)[-1])['packet']
scratch = Path(packet['investigation']['scratch'])
source = Path.cwd() / 'AGENTS.md'
script = scratch / 'inspect.py'
script.write_text('from pathlib import Path\nimport sys\nprint(Path(sys.argv[1]).read_text())')
finding = subprocess.check_output([sys.executable, '-B', str(script), str(source)], cwd=scratch, text=True).strip()
result = {'architecture': finding, 'work_packages': [{'id': 'A', 'objective': 'Verify', 'depends_on': [],
          'acceptance': 'Verified'}], 'source_refs': [], 'unresolved': []}
sid = '00000000-0000-0000-0000-000000000001'
if sys.argv[1] == 'codex':
    events = [{'type': 'thread.started', 'thread_id': sid}, {'type': 'turn.started'},
              {'type': 'item.completed', 'item': {'type': 'agent_message', 'id': '1', 'text': json.dumps(result)}},
              {'type': 'turn.completed', 'usage': {'input_tokens': 10, 'output_tokens': 4, 'cached_input_tokens': 0}}]
else:
    events = [{'type': 'system', 'subtype': 'init', 'session_id': sid, 'model': 'fixture', 'tools': ['StructuredOutput'],
               'mcp_servers': [], 'plugins': [], 'skills': []},
              {'type': 'assistant', 'session_id': sid, 'message': {'role': 'assistant', 'content': [
                  {'type': 'tool_use', 'name': 'StructuredOutput', 'id': 'f1', 'input': result}]}},
              {'type': 'user', 'session_id': sid, 'message': {'role': 'user', 'content': [
                  {'type': 'tool_result', 'tool_use_id': 'f1', 'content': 'Structured output provided successfully'}]}},
              {'type': 'result', 'subtype': 'success', 'is_error': False, 'num_turns': 2, 'structured_output': result,
               'result': json.dumps(result), 'usage': {'input_tokens': 10, 'output_tokens': 4}, 'total_cost_usd': 0}]
for event in events:
    print(json.dumps(event))
