import subprocess
import sys

from mini_agent import checks
from mini_agent.agent import LOOPS, Agent

class Cascade(Agent):
    name = "cascade"

    def __init__(self, *args, cheap="openai.gpt-4o-mini", strong="openai.gpt-6-luna", **kwargs):
        super().__init__(*args, **kwargs)
        self.cheap = cheap
        self.strong = strong


    def project_checks_pass(self):

        root = self.tools.root
        tests = subprocess.run([sys.executable, "-m", "pytest", "-q", "-m", "not slow"],
                               cwd=root, capture_output=True, text=True, timeout=300)
        lint = subprocess.run([sys.executable, "tools/lint.py", "src"],
                              cwd=root, capture_output=True, text=True, timeout=120)
        return tests.returncode == 0 and lint.returncode == 0

    def should_escalate(self, result):
        if result.stop_reason != "submitted":
            return True, f"no submit({result.stop_reason})"
        if not self.project_checks_pass():                # signal B
            return True, "project checks fail"
        return False, "accepted"

    def run(self, task):
        snapshot = checks.snapshot_workspace(self.tools.root)

        self.llm.model = self.cheap                       # tier 1
        first = super().run(task)
        escalate, reason = self.should_escalate(first)
        self.llm.log({"type": "cascade", "tier1_model": self.cheap, "escalate": escalate, "reason": reason})
        if not escalate:
            first.policy_stats["cascade"] = {"escalated": False, "reason": reason}
            return first

        checks.restore_workspace(self.tools.root, snapshot)   # undo tier 1's edits
        self.llm.model = self.strong                      # tier 2
        second = super().run(task)
        second.steps += first.steps
        second.wall_clock_s += first.wall_clock_s
        second.tool_calls += first.tool_calls
        second.policy_stats["cascade"] = {"escalated": True, "reason": reason, "tier1_steps": first.steps}
        return second


class Routing(Agent):
    name = "routing"

    def __init__(self, *args, cheap="openai.gpt-4o-mini", strong="openai.gpt-6-luna",
                 cheap_for=("failing-test",), **kwargs):
        super().__init__(*args, **kwargs)
        self.cheap = cheap
        self.strong = strong
        self.cheap_for = tuple(cheap_for)                 # feedback types that go to the cheap model

    def choose_model(self, task):
        # decided BEFORE the run, only from what the agent sees: the hint in its prompt comes from task["feedback"]
        feedback = task.get("feedback", "")
        if feedback in self.cheap_for:
            return self.cheap, f"{feedback} -> cheap"
        return self.strong, f"{feedback} -> strong"

    def run(self, task):
        model, reason = self.choose_model(task)
        self.llm.model = model                            # one model for the whole task, no second try
        self.llm.log({"type": "routing", "model": model, "reason": reason})
        result = super().run(task)
        result.policy_stats["routing"] = {"model": model, "reason": reason}
        return result


LOOPS["cascade"] = Cascade
LOOPS["routing"] = Routing
        