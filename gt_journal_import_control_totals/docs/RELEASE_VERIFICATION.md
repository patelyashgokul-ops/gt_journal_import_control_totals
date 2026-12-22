# Journal Import with Control Totals

Golok Technology · gt_journal_import_control_totals · 20.0.3.0.0 · USD 19 · OPL-1

## Environment and reproduction

22 December 2026, Windows x64, local Odoo Community 20.0 source, Python 3.14.6, PostgreSQL 18.4, psycopg2-binary 2.9.13, openpyxl 3.1.2, lxml 6.0.2. Edge 159 via Playwright 1.65.2. All records synthetic. The environment also logged an optional missing markdown2 dependency for mail attachment rendering.

Equivalent invocations below use short names for the disposable databases and omit local configuration, data and log paths. Use a dedicated data directory. Set M to the technical name. The previous version was installed from the original working tree before upgrading the database.

```text
odoo-bin -d U -i M --without-demo --stop-after-init --no-http
odoo-bin -d U -u M --stop-after-init --no-http
odoo-bin -d A -i account --without-demo --stop-after-init --no-http
odoo-bin -d A -i M --test-tags /M --http-port=18315 --stop-after-init --no-http
odoo-bin -d U --http-interface=127.0.0.1 --http-port=18313 --max-cron-threads=0 --no-database-list
odoo-bin shell -d U --no-http
odoo-bin -d C -i account --without-demo --skip-auto-install --stop-after-init --no-http
```

In a new disposable database prefixed gt162_disposable_ with the addon installed, run the following in Odoo shell. These tests commit. The measured race used the same harness with a temporary database prefix. Benchmark instrumentation wrapped validation.parse, _index and _existing with perf_counter and materialized the reference generator. For the maximum row measurement use 50 entries of 100 identical debit/credit pairs each and controls of 50,000 per side.

```python
from odoo.addons.gt_journal_import_control_totals.tests.test_import_concurrency import run
run(env)
run(env, True)
```

## Upgrade and accounting evidence

U held one 20.0.2.0.0 import before upgrade. After upgrade, batch 1 remained imported with the same SHA-256 (9184576be9af4c1faeb8b8a881e986a006ac7e44dea7e8fd25ac2a0744b48d7b) recomputed on its inline bytes, two staged items, move 1, two ledger items and claims 1 and 2. Expected, actual and original totals all read 1 entry, 2 rows and 10 per side. Source removal raised a user error. A renamed copy produced file_used.

PostgreSQL catalog inspection confirmed unique company/fingerprint, partial unique company/journal/md5(normalized) on references, unique batch/entry and unique move. The shape check requires a 64-digit hexadecimal file hash or a nonempty reference, normalized text, entry ID and journal. A digest collision could conservatively block an unrelated reference. Other Odoo writers are outside this reservation mechanism. Standard journal checks cover visible references at preflight time.

The first benchmark tried to load a registry during upgrade and hit a lock timeout. Initial simultaneous fixture setup conflicted on res_users. Both were restarted independently. In the completed race, backends 16744 and 12724 ran as owner and manager. T102 same batch produced one import and one busy response. T103 identical file and T104 overlapping references each yielded one import and one rolled-back conflict. T105 independent batches both imported. T106 import blocked a concurrent edit. T107 revalidation won and import succeeded on retry. T108 checked both registry conflicts. Seven drafts remained. Each successful single-entry import held exactly two claims, and unsuccessful batches held none.

## Browser evidence

The initial login exceeded 120 seconds during cold asset generation. The repeat used a longer navigation timeout. At 1440 × 1100, an accountant opened My Import Batches, downloaded both templates, entered independent 3 / 6 / 70,000 / 70,000 controls and uploaded a CSV with a 7,500 adjustment credit. Validation showed 69,500 credit, −500 difference. Python csv.DictReader found entry_balance and control_credit in the downloaded report. Replacing the source on the same batch with 8,000 credit showed SAL 50,000, EXP 12,000 and ADJ 8,000. The 760 × 980 form had 760 pixels of document width. The primary action moves into the compact action menu.

Batch 16 opened exactly three draft entries with source IDs. A ledger join independently counted six items, 70,000 per side, zero posted or wrong-company records and four claims. Batch 17 showed file_used and three existing-reference errors with no claims or entries. A manager saw both batches. A different company's user received 404 for template and source, RPC AccessError for batch and move, and no access via direct navigation. The six store captures are from that run. No live store submission was performed.

## Timings

Elapsed seconds on a shared development host, one CSV run each. Lookup sums three company-aware indexes and the visible move reference scan during validation. Validation includes parsing and lookup. Import includes preflight and commit. Times exclude UI and network. No per-process peak memory profile was recorded.

| Entries | Items | Parse | Lookup | Validate | Import |
|---:|---:|---:|---:|---:|---:|
|10|20|0.0021|0.0451|0.508|3.488|
|100|200|0.0149|0.0372|0.680|5.798|
|500|1,000|0.1069|0.0358|2.587|39.527|
|50|10,000|1.3801|0.9585|26.846|678.838|

An independent join of batches to registry, moves and items checked all 16 committed batches on U. Every imported batch matched counts and totals, all moves were drafts in the intended company, and every unimported batch had zero claims. The 10,000-row run produced 51 claims and 50,000 per side. This is a shell capacity test. No maximum-size browser response time is implied.

Use smaller independent imports for short request budgets. Existing journal history affects reference scans. The module performs grouped ORM creation and individual claim link assignments. Odoo still performs ordinary accounting checks.

## Distribution

SHA256SUMS identifies the 29 customer files. Syntax compilation covered production and test Python. The temporary verification archive used a single addon root and a positive inclusion list. CRC, traversal, extraction and byte comparisons succeeded. All eight PNGs decoded and the HTML image paths resolved. README, LICENSE and COPYRIGHT are included. Tests and internal evidence remain in development only. Verification archive SHA-256 was 13a228a7161e88c1ab194f551bdcc91047aed5299613e25254707da7d2f7b0c6. No customer ZIP is supplied.

The local Odoo LICENSE covers Community and account under LGPLv3. The addon depends on unmodified installed libraries, including openpyxl (MIT), lxml (BSD-3-Clause) and the Odoo PostgreSQL driver (LGPL with exceptions). No dependency source, binaries or fonts are redistributed. Original vector shapes and system-rendered Arial text were rasterized in Edge. The UI images show installed Community software with synthetic data. OPL-1 text and publisher copyright are included. This is a technical licensing review, not legal clearance.

The [Odoo vendor guidelines](https://apps.odoo.com/apps/vendor-guidelines) allow USD, OPL-1 and mailto links. The specified 33-character product name exceeds the suggested 25 characters. Retained by request. No separate approved store design prompt was identified. The store presentation follows the supplied provisional direction. Confirm branding and name before submission.
