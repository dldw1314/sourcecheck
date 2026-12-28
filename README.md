# Sourcecheck on StudioNet

[App](https://dldw1314.github.io/sourcecheck/) · [Verifier](https://explorer-studio.genlayer.com/address/0x15a6Dd7f92fF71898D306e005d8EA68833ada78d) · [Discovery](https://explorer-studio.genlayer.com/address/0x0491b2f5C82211e2d6278266EAE5382B042d9d99)

## Quote validation regression

The previous verifier measured raw input before normalization. A whitespace-only quote could match any body. The new verifier applies NFKC, case folding and whitespace collapse before enforcing 8–180 characters. It requires printable text with at least one letter or number. Rejected calls fail before consensus or storage. The archive check compares normalized text within a single identified post on the requested UTC day. This is substring matching, not authentication of the archive or the meaning of a quotation. Missing or ambiguous markup can produce an uncertain result.

[Direct StudioNet calls](review-evidence.json) include the same archive ID and UTC date for matching text, absent words, 8 spaces, 180 spaces and a padded short quote. For rejected inputs check execution and the empty get_case readback even when consensus accepts the transaction. The suite also covers a NASA claim, an incorrect football score and a one-minute kickoff mismatch. The public app only reads the current verifier. Earlier records are archived and old pending sessions are cleared. Old contracts and records are immutable.

Run python -m unittest test_scope_storage test_review test_integrity and node --test site/tests/*.test.mjs locally. With genlayer-py 0.19.0, python review_studio.py reads the archived transactions without new writes. With Chrome and Playwright, python test_review_ui.py checks public records. Older evidence below describes previous versions.

## Sourcecheck evidence integrity update

[Previous verifier](https://explorer-studio.genlayer.com/address/0xaeD4987c2b80C952CF4759327DaBcE788d0AAa03) · [Football cases](scope-evidence.json) · [News and archive cases](integrity-evidence.json)

The verifier checks individual publisher passages and rejects missing source data, invalid line references and conflicting decisive votes. It stores the selected passage and check time. Archive dates use UTC. The record shows a snapshot, not a guarantee of current truth. Semantic relevance, freshness and compound-claim detection remain imperfect. Run python test_integrity.py and node --test site/tests/*.test.mjs for offline tests.

### Earlier deployment
## Fixture identity regression

[Deployed verifier](https://explorer-studio.genlayer.com/address/0x5cEc10D0E361a25bA49409Fb52A4bE9D101FBaf6) · [Finalized evidence](scope-v1.json) · [Regression tests](site/tests/fixture.test.mjs)

The new verifier records the submitted Premier League pair, IDs, kickoff in UTC and score independently of the verdict. A controlled one-minute offset simulates stale preflight data. It does not claim the league rescheduled a match. Both pages use the saved fields. Legacy records cannot recover absent fields. Earlier deployment evidence below is historical.

# Sourcecheck

Sourcecheck finds public evidence for a news claim or question. Enter a sentence in Chinese or English and the app searches for publisher links automatically. It displays a True, False, or Uncertain result for a claim, or a source-backed brief for an open question.

## Live site

[Open Sourcecheck](https://dldw1314.github.io/sourcecheck/)

GitHub Pages serves the English frontend. The browser uses read-only StudioNet simulations to discover public sources and preview verdicts. Check claim requires a connected StudioNet wallet before lookup. Connecting and previews are free. No platform fee is collected. Shared records remain public without a wallet. Check claim requests wallet confirmation for eligible claims. The query and result become public, and a StudioNet test-token fee applies even for an uncertain verdict.

## Run locally

From the project directory, serve the bundled frontend.

```sh
python -m http.server 8770 --bind 127.0.0.1 --directory site/dist
```

Open [the local preview](http://127.0.0.1:8770/). To rebuild the frontend, run `npm install` and `npm run build` in `site`. The optional Python reference API can be started with `python server.py` after installing `genlayer-py==0.19.0`.

## Try it

1. Search for “NASA Artemis II launched in April 2026” to see automatic web source discovery and a wallet-confirmed GenLayer check.
2. Search for “Premier League: Manchester United vs Coventry City 2–1 on 2026-12-05” to check a score against the Premier League's official fixture feed. The score route requires an explicit Premier League label, both teams, a score in first-team order and an exact UTC date. No latest-match fallback.
3. Search for “What did Donald Trump post on 2026-12-11?” to see archived public posts, timestamps, and original Truth Social links. Coverage depends on what the archive has captured.
4. For a claim with eligible sources, select **Check claim** from a browser with an Ethereum wallet extension. Switch to StudioNet and approve the estimated-fee transaction. The app checks the consensus outcome, execution result, and final confirmation.

## Evidence and consensus

- `contracts/discovery.py` retrieves public search results, fixture data, and archived posts for the browser. The browser sends public news queries to StudioNet, which requests the relevant search feeds. Without usable evidence, the interface reports insufficient evidence.
- `site/src/public-lookup.mjs` ranks publishers, parses dated questions, and requests verdict previews. These simulations use an ephemeral SDK account and broadcast no transaction.
- `contracts/sourcecheck.py` contains the GenVM v0.4 contract. For submitted claims, the contract revisits the supplied sources, checks the evidence and records the result through GenLayer consensus. An open-question brief is available as a preview.
- `deploy.py` deploys the verifier, while `deploy.py --discovery` deploys the public search adapter. Both update `site/dist/network.json`. Finalized deployment records are in `deployment.json` and `discovery-deployment.json`.
- `verify_studio.py` runs the three StudioNet write paths with temporary test accounts and checks their finalized receipts. The results are saved in `verification-evidence.json`.

## Fixture scope regression checks

Run `node --test site/tests/fixture.test.mjs` from the repository root. No wallet or RPC required. The fixtures are synthetic. Only a full match to the score grammar in [fixture.mjs](site/src/fixture.mjs) can call verify_score. The browser never substitutes a league fixture for a cup claim. Unsupported formats are declined or routed to general verification. A missing date, unmatched opponent, ambiguous fixture or unfinished match cannot trigger the league write.

Finalized and shared views reconstruct the proposition from get_case. Historical cases retain their actual league scope. Labels fall back to stored team IDs when matching team metadata cannot be recovered. The old finalized receipt in verification-evidence.json predates this browser change.

## Before a transaction request

For web claims the browser simulates each selected source separately on StudioNet. With two publishers it also checks the combined result. Conflicts, failed checks, invalid citations or no decisive evidence stop the transaction request. A single decisive source may suffice. Domain grouping cannot establish independent reporting. A preview is not a finalized verdict and a later transaction may still cost test tokens or return Uncertain.

Input checks cover common predictions, subjective phrasing, ambiguous dates and pronouns, and some instruction-like text. Current claims exclude obviously older year/month URL paths. These heuristics cannot guarantee identity, freshness or immunity to prompt injection. Open questions remain previews. The archive shortcut accepts dated Trump post lookups or exact dated quotes only.

Run `node --test site/tests/*.test.mjs` for the offline suite. The tests use synthetic evidence and do not sign transactions. Pending receipts can be checked again after a reload in the same tab when session storage is available.
