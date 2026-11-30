# Key features

- **Multiple open sessions per register** — let one POS register hold several days open at once, opt-in per register so others keep the standard one-session behaviour.
- **Oldest-first discipline** — the register always opens into the oldest active session; a newer session cannot be closed before the older one.
- **Automatic opening balance handoff** — when a session closes, the next session's opening balance is rebuilt from the real closing balance, keeping the cash carry-over correct.
- **Confirmed balances are never overwritten** — only sessions still waiting for their opening cash control are updated; a cashier-confirmed count is preserved.
- **Session-aware URL routing** — opening a session from *Point of Sale → Orders → Sessions* loads that exact session in the browser, not whichever core considers current.
- **Register-level setting** — `pos_multi_session` is toggled in *Point of Sale → Configuration → Settings* per register, with no impact on registers that leave it off.
