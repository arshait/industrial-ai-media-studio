# Nebius activation

Exact steps from "promo codes arrived" to "ready to run live". Every command here is free: it reads or configures,
nothing creates a GPU, a bucket, a key or any billed resource. The steps that do create something (bucket, service
account, access key) are marked **CREATES** and are yours to run when you decide to.

Keep `IAMS_ALLOW_LIVE=0` until section 9 is all ticked.

## Status (2026-12-10)

| Item | State |
|---|---|
| Nebius account, AI Builder Program | done |
| AI Cloud promo code | **pending** (not in the email; support and Slack contacted) |
| Token Factory promo code | **pending** |
| Nebius CLI | **installed in WSL Ubuntu 24.04**: `nebius` 0.12.317 at `/usr/local/bin/nebius`, no profile yet |
| AWS CLI | Windows: installed. WSL: 2.43.6 at `/usr/local/bin/aws`, not configured |
| uv in WSL | 0.13.13; Linux environment `.venv-linux` built, offline tests pass there |
| WSL Linux user | **not created yet** (step 1) |

## Why WSL

The [official install page](https://docs.nebius.com/cli/install) supports Ubuntu and macOS only, and Nebius publishes no
Windows build (release 0.12.317 has `linux/x86_64`, `linux/arm64` and `darwin` artifacts only). The course code calls
the `nebius` binary (`gpu_utils.py`), so every part that touches GPUs runs **inside WSL Ubuntu**:
HW1, HW2 Q1–Q3, the industrial agent live, cleanup.

HW2 Q4–Q6 only call Token Factory over HTTPS: they run on **Windows** as they are, no CLI needed.

## 1. Create your WSL Linux user (once, interactive)

In PowerShell:

```powershell
wsl -d Ubuntu-24.04
```

It asks for a new UNIX username and password (local to this PC; not your Nebius login). Then, inside Ubuntu:

```bash
nebius version          # 0.12.317
aws --version           # aws-cli/2.43.6
uv --version            # 0.13.13
cd "/mnt/d/Zoomcamp/Production AI Agents/industrial-ai-media-studio"
```

In every later WSL session, set this once so uv uses the Linux environment and not the Windows `.venv`:

```bash
export UV_PROJECT_ENVIRONMENT=.venv-linux UV_LINK_MODE=copy
```

Once, as your new user, register the notebooks' kernel in WSL and re-check the environment:

```bash
uv sync --locked --extra notebooks --extra dev
.venv-linux/bin/python -m ipykernel install --user --name iams --display-name "Python (iams)"
.venv-linux/bin/python -m pytest -q        # offline tests; slow on /mnt/d, a few minutes
```

## 2. AI Cloud credits

From the course's Module 1 setup: the AI Cloud and Token Factory codes arrive in **separate emails**.

1. Open the [console](https://console.nebius.com/) and go to [Billing](https://console.nebius.com/billing/).
2. Click **Apply promo code**, enter the AI Cloud code, and click **Apply promo code** again.
3. Check that the balance went up in the [transactions list](https://console.nebius.com/billing/transactions). Write
   down the balance and the code's expiry date.

The course says the promo code works without adding a bank card. Without credits, don't start anything.

## 3. Token Factory credits and key

1. Follow the Token Factory promo email to apply its code in [Token Factory](https://docs.tokenfactory.nebius.com/quickstart),
   and check that its balance went up.
2. Create an API key there. Put it in the project's `.env` (git-ignored) as `NEBIUS_API_KEY=...`. Don't paste it into
   chats, screenshots or notebooks.
3. Check it, free (lists models, no inference), on Windows:

   ```powershell
   .venv\Scripts\python.exe scripts\check_token_factory.py
   ```

   Expect `NEBIUS_API_KEY <set, N chars>` and `listed zai-org/GLM-5.3-Flash (MODEL_NAME)`.

This is all HW2 Q4–Q6 need.

## 4. CLI authentication, tenant and project (in WSL)

Interactive flow from the [official guide](https://docs.nebius.com/cli/install#configure-the-nebius-ai-cloud-cli):

```bash
nebius profile create
```

1. Profile name: for example `zoomcamp`.
2. Keep the API endpoint `api.nebius.cloud`, authorization type `federation`, federation endpoint `auth.nebius.com`.
3. A browser tab opens on Windows: log in to the Nebius console. If it doesn't open, copy the URL the CLI prints into
   your browser ([no-browser guide](https://docs.nebius.com/cli/no-browser)).
4. Choose your **tenant** if you have more than one, then the **project**. Choose the project in **eu-north1**: the
   course's Sana Endpoint image lives in `cr.eu-north1.nebius.cloud`, and the lesson prices are for eu-north1.

Check, free:

```bash
nebius profile list                 # your profile marked [default]
nebius profile current
nebius iam whoami
nebius iam tenant list
nebius iam project list --parent-id <tenant-id>
nebius config get parent-id         # the project the CLI will use
```

To switch the project later: `nebius config set parent-id <project-id>`.
The profile, with its tokens, is in `~/.nebius/` inside WSL. Never copy it into the project.

## 5. GPU quota and H100 spot availability (free)

```bash
nebius quotas quota-allowance list --parent-id <tenant-id>      # look for H100 GPU limits in eu-north1
nebius capacity resource-advice list --parent-id <project-id>   # where H100 VMs can launch now
nebius billing v1alpha1 spot-price list                         # current spot prices
curl -s https://api.nebius.cloud/billing/v1alpha1/spot-price    # the same, as the course reads it
```

Needed at the peak: one H100 (HW2 Q1's Endpoint and HW2 Q2's Jobs run one after the other; HW1 is one Job). If the
H100 quota is 0, request an increase in the console now: HW2 is due 2026-12-14 23:59 UTC.

Spot prices change every 15 minutes and aren't capped. Read the H100 eu-north1 price just before HW1 and pass it with
`--price-per-hour`.

## 6. Storage bucket (CREATES: storage bills for what it holds)

Course lesson 1.4. Reuse a bucket if you have one, otherwise:

```bash
nebius storage bucket list --parent-id <project-id>     # free: what exists
nebius storage bucket create --name <your-bucket>       # CREATES a bucket
```

Put the name in `.env`: `BUCKET=<your-bucket>` (no `s3://`). If the bucket isn't in eu-north1, also set
`S3_ENDPOINT_URL=https://storage.<region>.nebius.cloud`.

## 7. AWS credentials for the bucket (CREATES a service account and an access key)

The Jobs write images to the bucket; `aws s3 cp` copies them back. The AWS CLI needs a Nebius service-account access
key. Follow the [Object Storage quickstart](https://docs.nebius.com/object-storage/quickstart): create a service account
with access to the bucket, create an access key for it, and save the secret **when it is shown, once**.

Then, **in WSL** (the GPU parts run there):

```bash
aws configure
#   AWS Access Key ID:     <access key id>
#   AWS Secret Access Key: <secret>          (typed, not echoed into files you commit)
#   Default region name:   eu-north1
#   Default output format: json
aws s3 ls s3://<your-bucket> --endpoint-url https://storage.eu-north1.nebius.cloud   # free check
```

The key goes to `~/.aws/credentials` in WSL, never into the project or `.env`.

## 8. `.env`

The project's `.env` (copied from `.env.example`, git-ignored) is shared by Windows and WSL:

| Variable | Needed for | Value |
|---|---|---|
| `IAMS_ALLOW_LIVE` | every live run | `0`; set `1` only for the session you run live |
| `NEBIUS_API_KEY` | HW2 (all), agent | Token Factory API key |
| `BUCKET` | HW1, HW2 Q2–Q3, agent | bucket name |
| `S3_ENDPOINT_URL` | optional | only outside eu-north1 |

Nothing else: the CLI profile and the AWS key live in their own folders.

## 9. Ready check

Windows (Token Factory):

```powershell
.venv\Scripts\python.exe scripts\check_settings.py
.venv\Scripts\python.exe scripts\check_token_factory.py
```

WSL (GPU):

```bash
.venv-linux/bin/python scripts/check_settings.py
.venv-linux/bin/python scripts/cleanup.py          # lists Endpoints and unfinished Jobs; expect none
```

- [ ] Both balances noted (AI Cloud, Token Factory).
- [ ] `NEBIUS_API_KEY <set>`, `MODEL_NAME` listed.
- [ ] WSL: `BUCKET <set>`, `nebius CLI found`, `aws CLI found`, `aws s3 ls` works.
- [ ] H100 quota above 0 in eu-north1.
- [ ] Cleanup lists nothing.

Then: [execution-guide.md](execution-guide.md).

## 10. Cleanup and billing check (after every live part)

```bash
.venv-linux/bin/python scripts/cleanup.py           # list
.venv-linux/bin/python scripts/cleanup.py --apply   # delete agent-... Endpoints, cancel unfinished Jobs (type DELETE)
nebius ai endpoint list --parent-id <project-id>
nebius ai job list --parent-id <project-id>
```

Then the console checks in [cleanup.md](cleanup.md), and **Billing → Usage** the next day.
