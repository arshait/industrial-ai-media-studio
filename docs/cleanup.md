# Cleanup

Run after every live part, also after a failed run. As of 2026-12-10, **no cloud resource has been created by this
project**.

## 1. Automatic, in the code

| Where | What |
|---|---|
| HW2 Q1 | `try: … finally: stop_endpoints()` (official) |
| HW2 Q2 | `finally: for job in jobs: cancel_job(job)` (official) |
| HW2 cleanup cell | `delete_agent_endpoints()`, `delete_unfinished_jobs(...)` (official 2.3 "Clean up") |
| HW1 | `finally: cancel_if_running(job)` |
| Industrial agent | `finally: backend.cleanup()` cancels Jobs that haven't ended |

## 2. Script

```powershell
powershell -ExecutionPolicy Bypass -File scripts\cleanup.ps1          # list only
powershell -ExecutionPolicy Bypass -File scripts\cleanup.ps1 -Apply   # asks you to type DELETE
```

It lists `agent-…` Endpoints and every Job that hasn't ended. With `-Apply` it uses the course's
`delete_agent_endpoints` and `delete_unfinished_jobs`. Jobs that already ended are left: they don't bill.

The same check as the homework:

```bash
nebius ai endpoint list
nebius ai job list
```

No Endpoint should be `RUNNING` and no Job unfinished.

## 3. Console

- [ ] **Serverless AI → Endpoints**: none running; delete stopped ones you don't need.
- [ ] **Serverless AI → Jobs**: none running.
- [ ] No DevLab (this project doesn't create one; check anyway).
- [ ] **Object Storage**: delete run data you don't need (`hw1/<run>/` from HW1, `iams/<batch>/` from the agent, the HW2 Job folders) after copying it.
- [ ] **Billing → Usage**, the next day: nothing still billing; compare with the balance you noted.
- [ ] Set `IAMS_ALLOW_LIVE=0` in `.env` again.
