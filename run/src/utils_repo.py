"""Repo models implement importable functions, including on the final turn."""

if __package__:
    from . import utils as _common
    from .utils import (
        clean_code_block, ensure_python_code_block, extract_code, get_filenames_without_extension,
        get_uuid, has_print, replace_spaces_with_commas, subproblem_description,
        subproblem_description_depend,
    )
else:
    import utils as _common
    from utils import (
        clean_code_block, ensure_python_code_block, extract_code, get_filenames_without_extension,
        get_uuid, has_print, replace_spaces_with_commas, subproblem_description,
        subproblem_description_depend,
    )


STRICT_GUIDELINES = """
## Guidelines:
- Implement the specified Python functions and include the necessary imports.
- Call the listed dependencies and provide concise comments explaining key steps.
- The evaluator calls the functions directly. Use function arguments and return values.
- Omit console I/O, an entry point, usage examples, tests and explanations.
"""

_TASK = """You are a Programming Expert. You always provide correct and reliable code solutions.

## Background of the whole problem:
{problem_description}

## Problem Description:
"""
_SINGLE = _TASK + """Generate the complete implementations for all subproblems in a single response.
{combined_subproblem_description}"""
_SINGLE_END = STRICT_GUIDELINES + """
Return all functions in a single Python code block.
```python
"""
PROMPT = _SINGLE + subproblem_description + _SINGLE_END
PROMPT_depend = _SINGLE + subproblem_description_depend + _SINGLE_END

_TURN = _TASK + """You need to complete the function {name}.
{statement}
"""
_HISTORY = """
## Pre-implemented functions:
{history}
"""
_DEPENDENCIES = """
## Dependency information:
Use the following pre-implemented functions: {dependencies}.
"""
_TURN_END = STRICT_GUIDELINES + """
Return only the requested function and its necessary imports in a single Python code block.
```python
"""
PROMPT1 = _TURN + _TURN_END
PROMPT2 = PROMPT3 = _TURN + _DEPENDENCIES + _HISTORY + _TURN_END
PROMPT4 = PROMPT5 = _TURN + _HISTORY + _TURN_END


def get_input(subproblem, turn_number, overall_turns, problem_description_now, history):
    return _common.get_input(
        subproblem, turn_number, overall_turns, problem_description_now, history,
        templates=(PROMPT1, PROMPT2, PROMPT3, PROMPT4, PROMPT5),
    )


def get_input_single(subproblem, turn_number, overall_turns, problem_description_now, history):
    return _common.get_input_single(
        subproblem, turn_number, overall_turns, problem_description_now, history,
        templates=(PROMPT, PROMPT_depend),
    )


def ensure_python_code_block_main(s, subproblem):
    return ensure_python_code_block(s)
