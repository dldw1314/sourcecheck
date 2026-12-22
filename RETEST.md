# Sourcecheck review regression report

Four new StudioNet writes used temporary test accounts on the existing [verifier](https://explorer-studio.genlayer.com/address/0xaeD4987c2b80C952CF4759327DaBcE788d0AAa03). Each finalized, was accepted and returned FINISHED_WITH_RETURN. A second read of get_case matched each saved result in [retest-evidence.json](retest-evidence.json).

## Compare the first two records without a wallet

The submitted Premier League score was Man Utd 2-1 Coventry City on 2026-12-05. We deliberately advanced the submitted kickoff by one minute to simulate stale preflight data. This did not require an actual schedule change. Both pages preserve both teams, the submitted UTC kickoff and score. The 16:36 record is Uncertain with kickoff_changed. The 16:35 control is False because the feed returned 3-1. The two other checks cover a NASA citation and a dated archived quote.

- [16:36 mismatch](https://dldw1314.github.io/sourcecheck/?case=0x748613fe002555e5dea3973b7c6ff81264c831bd-f650c52e19744b7ba9f0b96a8eacc7a2) | [Transaction](https://explorer-studio.genlayer.com/transactions/0x8421e30e409dcce718f2cc69f7bc3f7aa3ef25458cad567c8854ac255fd503d4) | INSUFFICIENT
- [16:35 control](https://dldw1314.github.io/sourcecheck/?case=0x82cbd427df8e7bab1f68e5a06f20a5f0feb95e59-353873e6a1fa4ccdaa7aafa0cd5b0798) | [Transaction](https://explorer-studio.genlayer.com/transactions/0x1df6ab7dc6ed31ce10ca03edb0faa8f873c3bb0fd05f258386159fa200bcee0a) | CONTRADICTED
- [Web citation](https://dldw1314.github.io/sourcecheck/?case=0x03794e43214787ad38c4c8cae0fcf70e29d042af-c3ef7aee2c864380813bf5e7a22c30d4) | [Transaction](https://explorer-studio.genlayer.com/transactions/0xf3aeb959a7a2eb625e305e9ca1291405ee453b397f80274a0726504cd34485d4) | SUPPORTED
- [Archived quote](https://dldw1314.github.io/sourcecheck/?case=0xaa62bba750bd3705ec6219eedb3080b49c620e3d-6b26002574ea4136b8eb44ac218b688f) | [Transaction](https://explorer-studio.genlayer.com/transactions/0x2f1df55d23cacb7fbad29f6c06eab5368aec16f921288191601d11e3a9e4dd32) | SUPPORTED

## Reproduce from the repository root

- Python 3.12: python -B -m unittest test_scope_storage test_integrity (14 passed, mocked feeds and consensus).
- Node: node --test --test-isolation=none site/tests/*.test.mjs (70 passed, including unsupported competitions and unmatched dates).
- With Playwright and Chrome: python test_public_ui.py checks eight saved public cases in two time zones and viewport widths (16 passed). Wallet cancellation, account rejection and pending session restoration use mocks. No wallet signature is requested.
- With genlayer-py 0.19.0: python retest_studio.py reads archived receipts and contract state. The optional --send mode is only for authorized StudioNet writes in a fresh copy without retest-evidence.json or .retest-*.json. Keep existing evidence intact.

The four writes exercised the verifier directly via SDK. They do not test wallet signing or automatic source discovery. The original rejected case remains historical. No existing transaction was edited.
