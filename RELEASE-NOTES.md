# 1.12.18

This stable release includes the improvements since the 1.12.7 preview:

- Preserve eligible funding choices and balances in service-payment pickers.
- Center the signed-out login actions and simplify account/service labels.
- Streamline Token BSC consent, eligible SMS assistance and return from the
  bank's identity-verification page. Android approval remains required for each
  shared message; manual entry and explicit operation verification remain available.
- Recover interrupted token setup using fresh bank login status. Preserve pending
  enrollment data and require bank acceptance before activation.
- Keep confirmed token status and explicit revocation in Settings; generated
  token codes remain internal.
- Include updated guidance in all seven languages. Terms 2026-10-22.2 require
  renewed acceptance while preserving the prior consent record.

Simplify account details and history: remove the repeated masked-number/currency
subtitle and the deposit-balance caption. Retain balance currency, credit labels
and the separate account-number disclosure/copy controls.

Add token-request diagnostics limited to step, HTTP status and protocol result
codes, excluding personal data, credentials and payloads. These help identify the
live verification failure; they do not establish that the bank error is resolved.
Preserve all pending enrollment data and existing operation protections.
