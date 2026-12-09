"""Control loops for Task 4."""

import json
from copy import deepcopy

from mini_agent.agent import LOOPS, Agent
from mini_agent.tools import ToolResult, Tools
from task4_agent_types.plan_execute import PlanAndExecute


class ReActTools(Tools):
    def schemas(self) -> list[dict]:
        # The starter shares the parameter dictionaries across all agents.
        schemas = deepcopy(super().schemas())
        for schema in schemas:
            parameters = schema["function"]["parameters"]
            parameters["properties"]["thought"] = {
                "type": "string",
                "description": "State the immediate purpose of this action in one short sentence.",
            }
            parameters["required"].append("thought")
        return schemas

    def execute(self, name: str, arguments: str) -> ToolResult:
        try:
            args = json.loads(arguments)
        except (TypeError, ValueError):
            return ToolResult(ok=False, error="Tool arguments must be a JSON object.")
        if not isinstance(args, dict):
            return ToolResult(ok=False, error="Tool arguments must be a JSON object.")

        thought = args.pop("thought", None)
        if not isinstance(thought, str) or not thought.strip():
            return ToolResult(ok=False, error="Include a short action purpose in 'thought'.")
        # The original call stays in the agent log. The tool takes its regular arguments.
        return super().execute(name, json.dumps(args))


class ExplicitReAct(Agent):
    name = "react_explicit"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.tools = ReActTools(self.tools.root, self.tools.notes_path, self.tools.timeout_s)
        self.system_prompt += "\nInclude a short 'thought' stating the purpose of each tool call."


class ActOnly(Agent):
    name = "act_only"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.system_prompt += "\nRespond with tool calls only. Omit commentary about the action."

    def prepare_step(self, step: int) -> None:
        # The client logs the original response. Replay only the action and its observations.
        for index, message in enumerate(self.messages):
            if message.step == step - 1 and message.role == "assistant":
                if message.tool_calls:
                    message.content = None
                else:
                    del self.messages[index]
                return


LOOPS[ExplicitReAct.name] = ExplicitReAct
LOOPS[PlanAndExecute.name] = PlanAndExecute
LOOPS[ActOnly.name] = ActOnly
