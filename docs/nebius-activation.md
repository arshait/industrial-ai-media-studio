# Nebius activation checklist

Do these in order once the credits arrive. Until every box is ticked, keep `IAMS_ALLOW_LIVE=0`.

Current status (2026-12-10): Nebius account and AI Builder Program membership exist. The promo email had no codes;
support and Slack have been contacted. **Credits pending. GPU and Token Factory execution pending credit activation.**

## 1. Credits

The course setup (Module 1 README) says AI Cloud and Token Factory codes arrive in **separate emails**.

- [ ] AI Cloud code received. In the [console](https://console.nebius.com/billing/): **Billing → Apply promo code**.
      Check the balance in the [transactions list](https://console.nebius.com/billing/transactions). Note the
      expiry date.
- [ ] Token Factory code received and applied in [Token Factory](https://docs.tokenfactory.nebius.com/quickstart).
- [ ] Write down both balances before the first run, to compare afterwards.

Without credits, a live run would bill a card or fail. Don't start one.

## 2. Quotas

- [ ] In the console, check the GPU quota for **H100 in eu-north1** (Serverless Jobs and Endpoints, preemptible).
      Homework 2 Q1 starts one Endpoint; Q2 one or more Jobs; HW1 one Job.
- [ ] If the quota is 0, request it before the HW2 deadline (2026-12-14 23:59 UTC).

## 3. Nebius CLI

- [ ] Install: [docs.nebius.com/cli/install](https://docs.nebius.com/cli/install). It isn't installed on this machine.
- [ ] Log in and create the profile for your project. `nebius-serverless` and `gpu_utils.py` use this profile.
- [ ] Check, free: `nebius ai endpoint list` and `nebius ai job list` both answer without errors.

## 4. Bucket and AWS CLI

- [ ] Bucket: reuse one or `nebius storage bucket create --name <your-bucket>` (Module 1, lesson 04). Storage bills
      for what it holds.
- [ ] Service-account access key, configured in the AWS CLI ([Object Storage quickstart](https://docs.nebius.com/object-storage/quickstart)).
- [ ] Check, free: `aws s3 ls s3://<your-bucket> --endpoint-url https://storage.eu-north1.nebius.cloud`
- [ ] `BUCKET=<your-bucket>` in `.env`.

## 5. Token Factory

- [ ] Create an API key, put it in `.env` as `NEBIUS_API_KEY`.
- [ ] Check the models are listed for your key: `zai-org/GLM-5.3-Flash` (`MODEL_NAME`) and the fallbacks
      `MiniMaxAI/MiniMax-M3.1-Flash`, `nvidia/Nemotron-3.5-Super-VL`.

## 6. Final check before going live

```powershell
.venv\Scripts\python.exe scripts\check_settings.py
powershell -ExecutionPolicy Bypass -File scripts\cleanup.ps1
```

- [ ] All settings `<set, N chars>`, both CLIs found.
- [ ] Cleanup lists no Endpoint and no unfinished Job.
- [ ] Read today's spot price: `curl -s https://api.nebius.cloud/billing/v1alpha1/spot-price` (needed for HW1).

Then follow [execution-guide.md](execution-guide.md).
