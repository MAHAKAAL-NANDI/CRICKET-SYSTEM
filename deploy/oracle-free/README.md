# Free Oracle VM deployment preparation

This directory prepares the cricket-only repository for a future Ubuntu VM. It does **not** activate a market poller.

## Important production gate

The current repository still has no verified live cricket market adapter. `config/target_event.json` deliberately sets:

- `polling_enabled: false`
- `telegram_market_updates_enabled: false`
- `status: BLOCKED_NO_VERIFIED_GUEST_MATCHED_SIDE_FEED`

Do not install a recurring systemd service or enable Telegram market updates until a real provider response for the target fixture has been captured, parsed, and tested. A server cannot solve a missing data-source contract.

## Oracle Cloud setup (free tier only)

1. Create an Oracle Cloud Free Tier account at https://www.oracle.com/cloud/free/.
2. Select an Always Free eligible compute shape only. Do not upgrade to Pay As You Go and do not create paid resources.
3. Create an Ubuntu 22.04 or 24.04 VM in an available Always Free shape.
4. Assign a reserved/static public IPv4 address to the VM (or reserve and attach one using the OCI networking console). Confirm the address remains attached after a reboot.
5. Restrict ingress to SSH from your own trusted IP. No inbound application port is needed; the monitor should make outbound HTTPS requests only.
6. Record the VM's public IPv4 address. Give that address to the market-data provider for allowlisting only after provider access is approved.

Free capacity, regional availability, identity checks, and card verification are controlled by Oracle. Always Free eligibility does not guarantee capacity or eliminate all possible charges if paid resources are selected.

## Prepare the VM

Copy/clone this repository onto the VM using your normal private-repository access method. Do not put a GitHub token in a shell command, file, or chat.

On Ubuntu, run:

```bash
sudo apt-get update
sudo apt-get install -y python3 python3-venv python3-pip git curl
cd cricket-market-monitor
bash deploy/oracle-free/preflight.sh
```

The preflight creates an isolated Python virtual environment, installs pytest, compiles the package, runs the repository tests, and verifies that live polling remains disabled.

## Secrets

Do not commit credentials. When the live source and Telegram runtime are implemented, provide secrets through a root-readable environment file or a dedicated secret manager. Never expose bot tokens in process arguments, logs, Git, or chat.

## Current status

**Prepared only — not deployed.** No VM has been created, no static IP has been assigned, no provider allowlist has been approved, and no recurring monitor service is installed or running.
