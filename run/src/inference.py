"""One prompt and output protocol for local and API inference."""

import argparse
import json
import os
import re
from pathlib import Path

from . import utils, utils_repo


def build_parser(backend, multi_turn):
    mode = "Multi-turn" if multi_turn else "Single-turn"
    parser = argparse.ArgumentParser(description=f"{mode} {backend} code generation")
    parser.add_argument("--input_file", required=True, help="Input JSON file")
    parser.add_argument("--output_dir", required=True, help="Per-problem inference outputs")
    parser.add_argument("--dataset", choices=["auto", "comp", "repo"], default="auto",
                        help="Use Comp or Repo prompts. By default inspect the input records.")
    if backend == "api":
        parser.add_argument("--model_name", required=True)
        for variable in ("API_KEY", "API_URL"):
            value = os.environ.get(variable)
            parser.add_argument(f"--{variable.lower()}", default=value, required=not value,
                                help=f"Defaults to the {variable} environment variable.")
    else:
        parser.add_argument("--model_path", required=True)
        parser.add_argument("--tensor_parallel_size", type=int, default=4 if multi_turn else 1)
    return parser


def resolve_dataset(problem, dataset):
    repo_fields = "domain" in problem or "source_file" in problem
    comp_fields = any(key in problem for key in ("problem-url", "time-limit", "sample-test", "rating"))
    if dataset == "auto":
        return "repo" if repo_fields else "comp"
    if dataset not in ("comp", "repo"):
        raise ValueError(f"Invalid dataset {dataset!r}")
    if (dataset == "comp" and repo_fields) or (dataset == "repo" and comp_fields and not repo_fields):
        raise ValueError(f"--dataset {dataset} conflicts with the fields of {problem.get('problem-id')!r}")
    return dataset


# Some Codeforces records include a scraped example section inside the statement
# or input field. Preserve ordinary mentions of examples in the specification.
_EXAMPLES = re.compile(
    r"^[ \t]*(?:examples?|samples?(?:[ \t]+(?:input|output|test(?: cases?)?))?)[ \t]*:?[ \t]*\r?$",
    re.IGNORECASE | re.MULTILINE,
)


def background(problem, dataset):
    description = problem["problem-description"]
    if dataset == "repo":
        return description
    sections = []
    for text in (description, problem.get("input"), problem.get("output")):
        if isinstance(text, str):
            text = _EXAMPLES.split(text, maxsplit=1)[0].strip()
            if text and text != "N/A":
                sections.append(text)
    # E.g. 1812G has an empty statement and only a scraped sample in "input".
    if not sections and isinstance(problem.get("title"), str):
        return problem["title"].strip()
    return "\n\n".join(sections)


def iter_prompts(problem, dataset, multi_turn):
    """The caller supplies the current generated code before requesting the next prompt."""
    tasks = problem["subproblems"]
    turns = problem["overall-turns"]
    if not tasks or turns != len(tasks):
        raise ValueError(f"Invalid turn count for {problem['problem-id']}")
    prompts = utils_repo if dataset == "repo" else utils
    description = background(problem, dataset)
    if multi_turn:
        history = []
        for turn, task in enumerate(tasks, 1):
            yield task, prompts.get_input(task, turn, turns, description, history)
            history.append(task["generated"])
    else:
        previous = ""
        for turn, task in enumerate(tasks, 1):
            prompt = prompts.get_input_single(task, turn, turns, description, previous)
            if turn == turns:
                yield task, prompt
            else:
                previous += "\n" + prompt


def make_generator(args, backend):
    # Lazy imports allow prompt checks and --help without a model runtime.
    if backend == "api":
        from .api import ChatModelAPI
        model = ChatModelAPI(api_url=args.api_url, api_key=args.api_key, model_name=args.model_name)

        def generate(prompt):
            return model.generate(prompt).choices[0].message.content
    else:
        from .local import ChatModel
        model = ChatModel(model_path=args.model_path, tensor_parallel_size=args.tensor_parallel_size)

        def generate(prompt):
            return model.generate([{"role": "user", "content": prompt}])[0].outputs[0].text
    return generate


def generate_problem(problem, dataset, multi_turn, generate):
    for task, prompt in iter_prompts(problem, dataset, multi_turn):
        response = generate(prompt)
        if not isinstance(response, str):
            raise ValueError(f"No text returned for {problem['problem-id']} / {task['name']}")
        if dataset == "comp" and multi_turn and task is problem["subproblems"][-1]:
            output = utils.ensure_python_code_block_main(response, task)
        else:
            output = utils.ensure_python_code_block(response)
        task.update(raw_response=response, original_output=output,
                    generated=utils.extract_code(output), prompt=prompt)


def check_cached(path, problem, settings):
    """Only resume complete results from the same model, inputs and exact prompts."""
    try:
        with path.open(encoding="utf-8") as file:
            saved = json.load(file)
        if saved.pop("_inference") != settings:
            raise ValueError("different inference settings")
        for task, prompt in iter_prompts(saved, settings["dataset"], settings["multi_turn"]):
            if task["prompt"] != prompt or utils.extract_code(task["original_output"]) != task["generated"]:
                raise ValueError("different prompt or incomplete output")
        for task in saved["subproblems"]:
            for key in ("prompt", "generated", "original_output", "raw_response"):
                task.pop(key, None)
        if saved != problem:
            raise ValueError("different source problem")
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise ValueError(f"Cannot resume {path}. Use a fresh --output_dir.") from error


def run_inference(args, *, backend, multi_turn):
    with open(args.input_file, encoding="utf-8") as file:
        problems = json.load(file)
    output = Path(args.output_dir)
    output.mkdir(exist_ok=True, parents=True)
    pending = []
    seen = set()
    for problem in problems:
        pid = problem["problem-id"]
        if not pid or Path(pid).name != pid or pid in seen:
            raise ValueError(f"Invalid or duplicate problem-id {pid!r}. Run prepare.py first.")
        seen.add(pid)
        dataset = resolve_dataset(problem, getattr(args, "dataset", "auto"))
        settings = {
            "dataset": dataset, "multi_turn": multi_turn, "backend": backend,
            "model": args.model_name if backend == "api" else args.model_path,
        }
        path = output / f"{pid}.json"
        if path.exists():
            check_cached(path, problem, settings)
        else:
            pending.append((path, problem, settings))
    # The merger reads every JSON file in this directory.
    if any(path.stem not in seen for path in output.glob("*.json")):
        raise ValueError(f"Unexpected results in {output}. Use a fresh --output_dir.")
    if not pending:
        return

    generate = make_generator(args, backend)
    for path, problem, settings in pending:
        print(f"Generating {problem['problem-id']}...", flush=True)
        generate_problem(problem, settings["dataset"], multi_turn, generate)
        problem["_inference"] = settings
        temporary = path.with_suffix(".json.tmp")
        with temporary.open("w", encoding="utf-8") as file:
            json.dump(problem, file, ensure_ascii=False, indent=4)
        temporary.replace(path)
