# Live agent run agent-20261229-123240

A live run of 3 records in which the PydanticAI agent started and checked the Nebius Jobs through its tools. It is separate from the 100-record run `cap-20261226-071128`, which fixed batch code drove.

- `tool-calls.json`: every model reply in order, with the model name, tokens, tool calls and what each tool returned. The model's thinking text is left out.
- `jobs.json`: the two Jobs as Nebius reported them after the run
- `state.json`: the saved run state, as the runner wrote it
- `summary.json`, `traces.jsonl`: as the runner wrote them. `accepted: 0` means that no image judge ran. `total_usd` leaves out the model tokens.
- `costs.json`: GPU and token cost, calculated after the run
- `run-log.txt`: the terminal log, with times in UTC. A settings warning and empty lines are removed.
- `samples/`: the image and audio pair of each record

What it does not show:

- **Resume:** no Job stopped early, so the agent never called `resume_missing_job`.
- **Image quality:** no person has labelled these images, and the paid image judge did not run.

In its last message the agent says the first Job "stopped early". That is wrong: the image Job completed normally, and an image Job never makes audio.
