# Third-party notices

## DataTalks.Club / Nebius course code

Files copied unchanged, or adapted, from
[DataTalksClub/production-ai-agents-for-media-generation](https://github.com/DataTalksClub/production-ai-agents-for-media-generation)
(commit `67c1929`):

| File here | Origin | |
|---|---|---|
| `homework-02/gen.py`, `agent_utils.py`, `gpu_utils.py`, `job_gen.py` | `02-multi-agent-media-workflows/code/` | unchanged |
| `homework-02/official/03-gpu-tools.ipynb`, `04-judge-loop.ipynb` | `02-multi-agent-media-workflows/code/` | unchanged |
| `homework-02/official/env.example.official` | `02-multi-agent-media-workflows/code/.env.example` | unchanged |
| `homework-02/judge-fixtures/*` | `02-multi-agent-media-workflows/assets/judge-fixtures/` | unchanged |
| `homework-02/gpu_tools.ipynb`, `judge_loop.ipynb` | built from the two official notebooks | edited as the homework asks |
| `iams/costs.py` (`calculate_cost`) | `01-consistent-media-generation-on-serverless-gpus/code/common.py` | function unchanged |
| `homework-01/hw1_job.py` | adapted from `02-multi-agent-media-workflows/code/job_gen.py` | adapted |
| `capstone/worker.py` | loads Sana and Kokoro through the worker image's `/app` Module 1 helpers | adapted |
| `capstone/audio_worker.py` | loads Kokoro through the worker image's `/app` Module 1 helpers | adapted |

Those files are under this license:

```text
The MIT License (MIT)

Copyright (c) 2026 Nebius and DataTalks.Club

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Runtime dependencies (not vendored)

Installed from PyPI by `uv sync`, under their own licenses: PydanticAI, openai, nebius-serverless (open source, not an
official Nebius product), python-dotenv, requests, Pillow, pydantic, JupyterLab, pytest.

The GPU worker image `docker.io/mnrozhkov/santa-worker:v0.1.0` and the Sana model
(`Efficient-Large-Model/Sana_1600M_1024px_diffusers`) are pulled at run time on the GPU and are under their own
licenses; check the model card's license before commercial use of the images.

The capstone also pulls the `vllm/vllm-omni:v0.24.0` image and two models at run time: `Tongyi-MAI/Z-Image-Turbo` and
`hexgrad/Kokoro-82M`. Both model cards listed Apache-2.0 on 29 Dec 2026. The container image is under its own license.
