# M4 source coverage review

> Scope update, 2026-12-20: the user accepted a fixed historical snapshot with simulated targets. The decision below records the earlier upstream-coverage gate. Its missing evidence remains unresolved; it does not block the explicitly limited comparison in the revised [metric contract](metric_definitions.md). See the [target execution notes](olist-m4-target-execution-notes.md).

Reviewed on 2026-12-20 against verified `main@9503ecd816f61ac4b18ab6f43010a7d8d544901a`.

Version/download provenance follow-up on the same date started from verified `main@ecd25ae494929e6c34102beb209cb15b9343d873`. The initial diagnostics below remain historical evidence; the follow-up adds a reproducible upstream file binding, not coverage approval.

**Decision: coverage remains unconfirmed. Do not lock official baseline/evaluation months or generate official targets.** Both official period lists remain unset. M4 stays In Progress; it has not reached the acceptance needed for the M5 handoff.

This review applies the existing [metric contract](metric_definitions.md) and [readiness gate](olist-m4-readiness.md). It does not relax them or replace source evidence with a coverage assumption.

## Evidence verified

| Evidence | Finding and limit |
| --- | --- |
| Local source identity | All nine CSVs parsed with the expected headers. SHA256/bytes matched the historical baseline and latest load audit; source/Bronze/Silver counts matched at 1,550,922 rows. This establishes local reproducibility, not upstream completeness |
| Successful load | Two recorded runs on 2026-11-04 each loaded all nine sources. The latest was `531dc059-b143-49f1-a5d2-a1cabb11fa47`. The audit records load time, file hashes/bytes and counts; it does not record a publisher extraction cutoff, sampling rule or month-level completeness |
| Month diagnostics | Independent original-order CSV counts, recorded statuses and observed days matched read-only Silver queries for all 99,441 orders. Calendar months without observations were retained as unconfirmed, including November 2016 |
| Existing core Gold | [PR #11 execution evidence](olist-m4-core-execution-notes.md) remains applicable. Core model/fixture success does not certify source coverage; this review did not rebuild Gold or rerun ingestion |
| Original warehouse | SHA256 before/after remained `b7e556cce8d663f29931c9bb0abc50ec3bd93fd96855d81808c00d99bb12c1f9` |

The [publisher's Kaggle API metadata](https://www.kaggle.com/api/v1/datasets/view/olistbr/brazilian-ecommerce), retrieved on 2026-12-20, describes roughly 100k orders from 2016–2018. It reports current version 2 and an update on 2021-10-01, alongside older version-history entries. These release metadata are not an extraction/as-of declaration or a monthly completeness guarantee. At the initial review, no retained release manifest binding the reviewed local files to a specific publisher release was found in the reviewed project artifacts. Matching the API's total bytes alone cannot establish that binding. The follow-up below now establishes byte identity through fresh versioned downloads; it does not recover the original acquisition receipt.

Local filesystem timestamps, the 2026 load timestamps and the latest event timestamps are also not source extraction cutoffs. A newer publication date does not establish that every order's recorded status was refreshed then.

## Follow-up: version identity and download records

Two explicitly versioned public archives were downloaded on 2026-12-20 into local private storage. No original source file was replaced or re-ingested. Every ZIP member was streamed through SHA256 and compared with the corresponding local CSV and its existing baseline hash.

| Requested Kaggle version | Returned storage version ID | Archive bytes | Local CSV hashes matched | Reviews rows / bytes |
| --- | --- | ---: | ---: | ---: |
| [2](https://www.kaggle.com/api/v1/datasets/download/olistbr/brazilian-ecommerce?datasetVersionNumber=2) | `2669146` | 44,717,580 | 9 / 9 | 99,224 / 14,451,670 |
| [7](https://www.kaggle.com/api/v1/datasets/download/olistbr/brazilian-ecommerce?datasetVersionNumber=7) | `195341` | 44,802,190 | 8 / 9 | 100,000 / 14,409,007 |

Archive SHA256 values were `967e41e04fc306fe604e2a693f488995a8b41e5047418f8a5c8e4abd6deca784` for version 2 and `d521eb1d4a8b6dae030aa429380787261d3b04cd95bee0f43f18cb9cb18ffebb` for version 7. The local nine-file snapshot reproduces the currently served version-2 artifact `2669146`. This is a verified file-to-release binding, not proof that the original download used that URL or that no other release shares those bytes. Preserve the explicit version, storage ID, retrieval time and member hashes together; do not identify a release from the version number alone.

Only the reviews file differs between these two archives. Orders, items, payments, products, customers, sellers, geolocation and category translation are byte-identical. In particular, the 2021 artifact supplies no changed order statuses compared with the older artifact. A later publication date therefore does not provide the missing order-maturity evidence.

The [dataset DOI](https://doi.org/10.34740/KAGGLE/DSV/195341) resolves to version 7. [DataCite metadata](https://api.datacite.org/dois/10.34740/KAGGLE/DSV/195341) records publication year 2018 and registration in 2019, but no extraction-date entry or description. Do not cite that older DOI as an exact nine-file identity for the local snapshot. The archives contain nine CSVs each, no extraction README/manifest and no ZIP comment. Storage Last-Modified values (2021-10-01 and 2019-10-06 respectively) and ZIP timestamps are packaging metadata, not extraction cutoffs.

Targeted local searches found no matching original acquisition record in the checked PowerShell/Bash/IPython histories, six readable Chrome/Edge download histories, or the date-scoped 2026-10-25 task record. One additional browser profile was locked and could not be checked with a consistent read-only transaction; it is not counted as a negative result. A scoped 40–50 MB ZIP search in Downloads, Documents, Desktop and the IT workspace also found no retained candidate outside the new evidence copies. These are bounded negative findings, not proof that a download never occurred or that no receipt exists elsewhere. No browser was closed or changed. Credentials were not read; unrelated history was not retained.

**Follow-up decision:** reproducible release identity is now verified. Original acquisition history remains unverified, and extraction/status cutoffs, population completeness and cohort maturity remain unresolved. The new acquisition receipt satisfies repeatable file provenance; it does not unlock official periods or targets. Assessment: share these provenance findings with the stated caveats, while keeping the coverage gate blocked.

## Observed months, not approved coverage

| Purchase month | Orders | Delivered | Active-status rows | Observed days / calendar days |
| --- | ---: | ---: | ---: | ---: |
| 2018-02 | 6,728 | 6,555 | 70 | 28 / 28 |
| 2018-03 | 7,211 | 7,003 | 165 | 31 / 31 |
| 2018-04 | 6,939 | 6,798 | 121 | 30 / 30 |
| 2018-05 | 6,873 | 6,749 | 84 | 31 / 31 |
| 2018-06 | 6,167 | 6,099 | 46 | 30 / 30 |
| 2018-07 | 6,292 | 6,159 | 74 | 31 / 31 |
| 2018-08 | 6,512 | 6,351 | 70 | 31 / 31 |
| 2018-09 | 16 | 0 | 1 | 11 / 30 |
| 2018-10 | 4 | 0 | 0 | 4 / 31 |

Active-status rows mean recorded `created`, `approved`, `invoiced`, `processing` or `shipped` statuses; they are diagnostics, not proof that those orders will change. February–July retains 560 such rows. June and July each also have three delivered orders without a customer-delivery timestamp. Preserve those delivered orders under the existing purchase-month/status metric; do not drop them to make coverage look complete. These exceptions require a documented interpretation, not an automatic conclusion that every affected month is incomplete.

August's daily counts fall to 14 orders on August 29, four on August 30 and one on August 31. The last two days' five orders are all canceled. September has 15 canceled orders and one shipped order; October has four canceled orders. Daily presence through August 31 therefore does not establish a complete August cohort. Sparse or missing observations do not establish zero business activity either.

Observed purchase timestamps span `2016-09-04 21:15:19` to `2018-10-17 17:30:18`; the latest recorded customer delivery is `2018-10-17 13:22:46`. The latest estimated delivery is `2018-11-12 00:00:00`, a planned date rather than an observation cutoff. None supplies the missing extraction definition or status-history evidence.

The sensitivity window, February–April baseline and May–July evaluation, remains exploratory. The earlier March–May / June–August candidate is also unapproved. Excluding suspicious tail months does not prove July is the last eligible full month. No windows were selected from target gaps, ranks or desired results.

## Evidence required to unlock M4

| Gap | Required evidence and acceptance |
| --- | --- |
| Release provenance: reproducible binding verified | The new versioned receipt and member hashes bind all nine local files to artifact `2669146` served for version 2. Retain these as the equivalent reproducible record. The original historical download receipt was not recovered; neither record supplies extraction or completeness evidence |
| Source cutoff and population | Publisher/source extraction or as-of documentation defining the order population, inclusion/exclusion rules, purchase-date cutoff and status-update cutoff. Publication, download and load dates must be distinguished |
| Month completeness and boundaries | Source control totals, extraction/filter rules or equivalent publisher evidence explaining whether each proposed month is fully included, any omissions and the August/September/October tail. Reconcile controls to the declared published population; this does not require claiming all Olist company transactions were released |
| Order maturity | A documented snapshot/final-status interpretation or later comparable snapshot showing how retained active statuses and delivery-date exceptions affect delivered GMV. Do not assume a zero-active-status threshold or silently remove exceptions |
| Formal period decision | Once the above are resolved, identify the last three consecutive covered full months and the immediately preceding three covered months; record included/excluded months and reasons before generating targets |

A coverage note or owner approval without supporting evidence does not close these gaps. Until they are resolved, keep official periods unset and official generation blocked. Missing records must not become covered zero actuals.

## M4 scope and M5 handoff

This task produced coverage diagnostics and an evidence-gap assessment only. It did not run an official generator, write a target seed/manifest, build performance, change the metric contract, rebuild the warehouse or start M5 work. Calculation scripts and detailed diagnostics remain local.

The eight core Gold models are implemented. Remaining M4 work is coverage confirmation and period locking, official generator/seed/manifest, target-month calendar extension, performance model and its gap/achievement/shortfall/coverage tests, then full-data acceptance and reproducibility evidence. M5's official exports/rerun handoff should follow that acceptance; it is not ready yet. Keep this work focused on M4.
