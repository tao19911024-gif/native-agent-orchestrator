from pathlib import Path
import sys

import pytest

from foundry_runtime import _foundry_dispatch as dispatch, _native_session, foundry_goal as goal
from foundry_runtime._foundry_native_request import build_prompt
from test_installed_runtime import Analyst, external, git, offline


@pytest.mark.parametrize('policy,edit', [('delta', True), ('delta', False), ('full', True)])
def test_amendment_panel_and_recovery(external, tmp_path, monkeypatch, policy, edit):
    tree, scope, order, _ = external
    base = git(tree, 'rev-parse', 'HEAD')
    prior_folder, folder = tmp_path / 'prior', tmp_path / 'amended'
    for i in range(40):
        (tree / f'file{i}.py').write_text('def run(): return 1 / 0\n')
    git(tree, 'add', '.')
    git(tree, 'commit', '-qm', 'candidate')
    prior = git(tree, 'rev-parse', 'HEAD')
    marker = 'Preserve the existing API and verify its caller.'
    gap = {'severity': 'P1', 'file': 'file9.py', 'line': '1', 'summary': 'The required path divides by zero.'}
    exposed = {**gap, 'file': 'file2.py', 'summary': 'The new file0 caller invokes this failing path.'}
    packets = []

    class Reviewer(Analyst):
        def __call__(self, request):
            result = super().__call__(request)
            packets.append(request)
            findings = [gap]
            if (tree / 'file0.py').read_text().startswith('from file2'):
                findings.append(exposed)
            return {**result, 'verdict': 'BLOCK', 'findings': findings}

    monkeypatch.setattr(goal, 'NativeAnalyst', Reviewer)
    initial = goal.run_review(order, prior_folder, Path(sys.executable), target_worktree=tree,
                              base_commit=base, candidate_commit=prior, project_record=scope.record())
    assert initial['review_range']['scope'] == 'full'
    assert all(len(req['packet']['changed_files']) == 40 for req in packets)
    packets.clear()
    monkeypatch.setattr(_native_session, 'read_session_worktree', lambda _: tree)
    original = dispatch.coding_argv
    def coding(*args, **kwargs):
        argv = original(*args, **kwargs)
        if edit:
            argv[-1] += ("; import subprocess; Path('file0.py').write_text('from file2 import run\\nrun()\\n'); "
                         "subprocess.run(['git','commit','-qam','changed caller'],check=True)")
        return argv
    monkeypatch.setattr(dispatch, 'coding_argv', coding)
    kwargs = {'review_scope': 'full'} if policy == 'full' else {}
    result = goal.run_goal(order, folder, Path(sys.executable), coding_launcher='exec',
                           amend_from=prior_folder/'outcome.json', coding_session='fixture-session',
                           amend_prompt=marker, project_record=scope.record(), **kwargs)
    selected = result['review_range']
    assert selected == {'scope': policy, 'goal_base_commit': base, 'previous_candidate': prior,
                        'base_commit': prior if policy == 'delta' else base,
                        'candidate_commit': git(tree, 'rev-parse', 'HEAD')}
    assert result['status'] == 'review_blocked'
    assert len(packets) == 2 and packets[0]['call_id'] != packets[1]['call_id']
    for request in packets:
        packet = request['packet']
        assert packet['review_range'] == selected and packet['base_commit'] == selected['base_commit']
        assert marker in packet['operator_rulings']
        assert packet['prior_review']['findings'][0]['finding'] == gap
        if policy == 'full':
            assert len(packet['changed_files']) == 40
        else:
            assert packet['changed_files'] == (['file0.py'] if edit else [])
            for backend in ('codex', 'claude', 'agy'):
                rendered = build_prompt(request, backend, ValueError)
                assert b'prior P0/P1 still blocks' in rendered and b'delta newly exposes' in rendered
                assert b'full original base-to-candidate acceptance scope still applies' not in rendered
    assert all(review['findings'] == ([gap, exposed] if edit else [gap]) for review in result['reviews'])
    assert goal.recover_goal(order, folder) == result
    assert len(packets) == 2
    next_round = goal.prepare_goal(order, tmp_path/'next', Path(sys.executable),
                                   amend_from=folder/'outcome.json', coding_session='fixture-session')
    assert next_round['options']['review_scope'] == policy


def test_incomplete_or_rewritten_candidate_keeps_full_scope(external):
    from foundry_runtime._foundry_goal_delivery import review_window
    tree, *_ = external
    base = git(tree, 'rev-parse', 'HEAD')
    git(tree, 'commit', '--allow-empty', '-qm', 'reviewed')
    previous = git(tree, 'rev-parse', 'HEAD')
    git(tree, 'checkout', '-q', '-b', 'revised', base)
    git(tree, 'commit', '--allow-empty', '-qm', 'rewritten')
    head = git(tree, 'rev-parse', 'HEAD')
    for pair in ([{'verdict': 'BLOCK'}], [{'verdict': 'PASS'}, {'verdict': 'BLOCK'}]):
        window = review_window(goal, tree, base, base, head,
                               {'candidate_commit': previous, 'reviews': pair}, 'delta')
        assert window['scope'] == 'full' and window['base_commit'] == base and window['reason']
