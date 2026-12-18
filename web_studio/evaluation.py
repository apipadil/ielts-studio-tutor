"""Process-isolated offline assessment. The answer travels through a local pipe only."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Timer
from time import sleep

from .coach import TASK, TASKS
from .model_feedback import ModelReply, assess_with_optional_model
from .quota import QuotaStop, check_spend_signal

TIMEOUT = 3.0
SIMULATED_SPEND_ERRORS = {'quota': (429, 'insufficient_quota'), 'rate_limit': (429, 'rate_limit_exceeded'),
                          'billing': (402, 'payment_required')}
MODES = ('local', 'reject', 'stall', *SIMULATED_SPEND_ERRORS)


@dataclass(frozen=True)
class LocalEvaluator:
    mode: str = 'local'
    timeout: float = TIMEOUT

    @property
    def guarded(self):
        return self.mode in SIMULATED_SPEND_ERRORS

    def __call__(self, task_id, answer):
        # Never pass writing in a command-line argument, an environment variable, or a log.
        try:
            child = subprocess.run([sys.executable, '-E', '-S', '-m', 'web_studio.evaluation', self.mode, task_id],
                                   cwd=Path(__file__).resolve().parents[1], input=answer.encode('utf-8'),
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   timeout=self.timeout, check=True,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except subprocess.TimeoutExpired:
            # subprocess.run kills and reaps its child before raising.
            raise TimeoutError('Offline evaluation exceeded its deadline') from None
        result = json.loads(child.stdout)
        if isinstance(result, dict) and 'quota_stop' in result:
            raise QuotaStop(result['quota_stop'])
        if not isinstance(result, dict) or not isinstance(result.get('status'), str):
            raise ValueError('Invalid offline checker envelope')
        return result


def _main():
    mode, task_id = sys.argv[1:]
    if mode not in MODES:
        raise ValueError('Unknown offline evaluator mode')
    # Ensure even an orphaned worker (server hard-killed) exits on both platforms.
    cutoff = Timer(5, os._exit, args=(124,))
    cutoff.daemon = True
    cutoff.start()
    try:
        answer = sys.stdin.buffer.read(24_001).decode('utf-8')
        if len(answer) > 6000:
            raise ValueError('Input too long')
        if mode in SIMULATED_SPEND_ERRORS:
            check_spend_signal(*SIMULATED_SPEND_ERRORS[mode])
        task = TASKS[task_id]
        if mode == 'stall' and task_id == TASK:
            sleep(60)  # synthetic fixture, reached only by a demo switch
        local = task.assess(answer)
        if mode == 'reject' and task_id == TASK:
            local = assess_with_optional_model(task.prompt, answer, local, approved=True, authorized_route='offline-test',
                                               request=lambda _: ModelReply('offline-test', '{"start":0,"quote":"invented excerpt","correction":"test"}'))
        sys.stdout.buffer.write(json.dumps(local).encode('utf-8'))
    except QuotaStop as exc:
        sys.stdout.buffer.write(json.dumps({'quota_stop': exc.reason}).encode('ascii'))
    finally:
        cutoff.cancel()


if __name__ == '__main__':
    _main()
