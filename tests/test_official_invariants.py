"""Homework 2 must run the official course code: check that nothing drifted.

- The copied course files are byte-identical to the official repository (when it is next to us).
- The built notebooks are up to date with scripts/build_notebooks.py.
- Every official code cell is in the homework notebook unchanged, except the edits the
  homework asks for; the settings the homework says to keep are still there.
"""

import hashlib
import sys

import nbformat
import pytest

from conftest import COURSE, HW2, ROOT

sys.path.insert(0, str(ROOT / "scripts"))
import build_notebooks  # noqa: E402

OFFICIAL_M2 = COURSE / "02-multi-agent-media-workflows"
COPIES = {
    "gen.py": "code/gen.py",
    "agent_utils.py": "code/agent_utils.py",
    "gpu_utils.py": "code/gpu_utils.py",
    "job_gen.py": "code/job_gen.py",
    "official/03-gpu-tools.ipynb": "code/03-gpu-tools.ipynb",
    "official/04-judge-loop.ipynb": "code/04-judge-loop.ipynb",
    "judge-fixtures/02-first-image.png": "assets/judge-fixtures/02-first-image.png",
    "judge-fixtures/2b_gift_under_stars.webp": "assets/judge-fixtures/2b_gift_under_stars.webp",
    "judge-fixtures/h100_k01_illustration.png": "assets/judge-fixtures/h100_k01_illustration.png",
    "judge-fixtures/h100_k01_clip.mp4": "assets/judge-fixtures/h100_k01_clip.mp4",
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.skipif(not OFFICIAL_M2.is_dir(), reason="official course repo not next to the project")
@pytest.mark.parametrize("ours, theirs", COPIES.items())
def test_copies_are_identical_to_the_course(ours, theirs):
    assert sha(HW2 / ours) == sha(OFFICIAL_M2 / theirs)


@pytest.mark.parametrize("path", build_notebooks.BUILDS)
def test_built_notebooks_are_up_to_date(path):
    built = build_notebooks.BUILDS[path]()
    on_disk = nbformat.read(path, as_version=4)
    assert [c.source for c in built.cells] == [c.source for c in on_disk.cells], \
        "run: python scripts/build_notebooks.py"
    assert all(not c.get("outputs") for c in on_disk.cells if c.cell_type == "code"), \
        "prepared notebooks carry no outputs: outputs only come from live runs"


def code_cells(path):
    return [c.source for c in nbformat.read(path, as_version=4).cells if c.cell_type == "code"]


GPU_EDITED = ["IDEA = (", "options = []  # (path, prompt)", "def generate_keyframe_options(prompts",
              'job_instructions = """', "event_stream_handler=NamedCallback(media_agent)",
              "event_stream_handler=NamedCallback(job_agent)"]


def test_gpu_tools_keeps_every_other_official_cell_unchanged():
    ours = code_cells(HW2 / "gpu_tools.ipynb")
    for cell in code_cells(HW2 / "official" / "03-gpu-tools.ipynb"):
        if not any(anchor in cell for anchor in GPU_EDITED):
            assert cell in ours, f"official cell changed or missing:\n{cell[:200]}"


def test_gpu_tools_homework_settings():
    src = "\n".join(code_cells(HW2 / "gpu_tools.ipynb"))
    assert src.count('gpu="h100"') == 2 and src.count('pricing="spot"') == 2
    assert "KEYFRAME_SIZE = (832, 480)" in src and 'size="832x480"' in src
    assert 'SANA_MODEL = "Efficient-Large-Model/Sana_1600M_1024px_diffusers"' in src
    assert "MAX_OPTIONS = 4\n" in src
    assert "if not 1 <= len(prompts) <= MAX_OPTIONS:\n        raise ModelRetry" in src
    assert "finally:\n    stop_endpoints()" in src
    assert "finally:\n    for job in jobs:\n        cancel_job(job)" in src
    assert "delete_agent_endpoints()" in src and "delete_unfinished_jobs([job.id for job in jobs])" in src
    assert ("Write 6 different prompts for the idea and generate them with one call to\n"
            "generate_keyframe_options.") in src and "Write 4 different prompts" not in src
    assert ('"Leo\'s birthday card. Leo, 9, wished for a red bicycle. Show the bicycle with a big bow "\n'
            '    "on its handlebars, on a green lawn on a sunny morning, with balloons tied to a fence "\n'
            '    "behind it, in a whimsical children\'s-book style. "\n'
            '    "No people, no faces, no text, no logos."') in src
    assert "Emma" not in src.split("IDEA = (")[1].split(")")[0]


def test_gen_py_seed_and_settings_unchanged():
    gen = (HW2 / "gen.py").read_text()
    assert '"seed": 7,' in gen and '"num_inference_steps": 20,' in gen


def test_agent_utils_model_unchanged():
    from agent_utils import FALLBACK_NAMES, MODEL_NAME

    assert MODEL_NAME == "zai-org/GLM-5.3-Flash"
    assert FALLBACK_NAMES == ("MiniMaxAI/MiniMax-M3.1-Flash", "nvidia/Nemotron-3.5-Super-VL")


def test_judge_loop_uses_official_cells_and_homework_settings():
    ours = code_cells(HW2 / "judge_loop.ipynb")
    official = code_cells(HW2 / "official" / "04-judge-loop.ipynb")
    for anchor in ["class Review(BaseModel):", "CASES = {", "class Card:", "def gate(card: Card",
                   "def generate_keyframe_options(ctx", "async def review_image(ctx", "def generate_video(ctx",
                   'media_instructions = """', 'IMAGE_JUDGE = f"""', "test = Card()"]:
        cell = next(c for c in official if anchor in c)
        assert cell in ours, anchor
    src = "\n".join(ours)
    assert "card = Card(max_batches=1)" in src
    assert "result = await media_agent.run(brief, deps=card, event_stream_handler=q6_callback)" in src
    assert "for _ in range(5):" in src and "matches += result.output.verdict == expected" in src
    assert "max_options: int = 4" in src and "max_batches: int = 2" in src  # Card defaults untouched
