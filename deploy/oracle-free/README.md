# Archived: Oracle deployment preparation

**This is not the active deployment plan. Do not create an Oracle account or VM.** The user requires a no-cost setup and cannot complete Oracle signup.

The scripts and notes in this directory are retained for historical reference only. They do not deploy or start the monitor.

## Why the no-server route is not ready

- GitHub-hosted scheduled workflows have a minimum 5-minute interval, so they cannot provide the required 60-second refresh.
- Standard hosted runners do not provide a dependable fixed outbound IP for provider IP allowlisting.
- Sportbex documents production access as requiring an active plan and whitelisted server IP. Its separate trial panel is not proof of unattended free API access from GitHub Actions.

## Safety gate

The monitor remains intentionally blocked until a no-cost provider offers unattended access without a fixed-IP requirement and a real target-market response is validated. Do not enable polling or recurring Telegram updates based on sample documentation payloads.

Current configuration must remain:
- polling_enabled: false
- telegram_market_updates_enabled: false
- status: BLOCKED_...

No Oracle VM, static IP, paid provider plan, or production service has been created.
