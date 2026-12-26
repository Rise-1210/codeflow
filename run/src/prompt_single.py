"""Comp single-turn prompts and the shared per-function descriptions."""

subproblem_description = """
## Subproblem {name}
# Description:
You need to complete the function {name}.
{statement}
"""
subproblem_description_depend = subproblem_description + """Use these functions: {dependencies}.
"""

_TASK = """You are a Programming Expert. You always provide correct and reliable code solutions.
Generate the complete implementations of all subproblems in a single response.

## Background of the whole problem:
{problem_description}

## Problem Description:
{combined_subproblem_description}"""
_GUIDELINES = """
## Guidelines:
- Infer helper parameters and return values from the descriptions. Use the listed dependencies.
- Provide clear and concise comments explaining key parts of the code.
- Implement the complete program logic in the zero-argument function {name}.
- Read from stdin and write the required output to stdout.
- The evaluator calls {name}(). Do not call it yourself or include a main guard.
- Begin the final function as follows:
import sys
def {name}():
    input = sys.stdin.read().split()

Return all functions and necessary imports in a single Python code block.
```python
"""

PROMPT = _TASK + subproblem_description + _GUIDELINES
PROMPT_depend = _TASK + subproblem_description_depend + _GUIDELINES
