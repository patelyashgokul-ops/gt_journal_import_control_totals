# Journal Import with Control Totals

Golok Technology · gt_journal_import_control_totals · 20.0.3.0.0 · USD 19 · OPL-1

## Animated banner update

The manifest cover and listing hero now share static/description/banner.gif. The original PNG is retained. Edge confirmed playback at 375, 768 and 1440 pixels with Odoo Bootstrap, a 2:1 aspect ratio and no horizontal page overflow. The GIF loops indefinitely with 160 frames over 14.4 seconds. All 30 files passed tests/check_delivery.py. Live marketplace rendering remains untested. Earlier checks below describe prior revisions.

## Listing revision after release verification

The approved Golok Technology listing reference was supplied after the original verification. The current index follows its ten-section design and uses the existing module banner, separate icon and six genuine screenshots. The manifest now includes an HTTPS Gmail compose link for Live Demo. The listing demo and support links use mailto. The saved HTML was checked locally in Edge at 320, 375, 768, 992, 1024, 1280 and 1440 pixels with and without the Odoo Bootstrap stylesheet. All eight images loaded without horizontal page overflow. The Gmail URL reached Google sign-in over HTTPS. The signed-in composer and live marketplace were not tested.

SHA256SUMS covers the updated HTML and manifest. The 29 files passed tests/check_delivery.py including exact subject and recipient checks. Archive hashes, installation tests and the release decision below apply to the earlier revision. No new release archive was generated.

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
python .test/package.py
python tests/check_delivery.py .test/verify.zip
odoo-bin -d C -i M --without-demo --skip-auto-install --http-port=18316 --addons-path=standard-addons,.test/extracted --stop-after-init --no-http
odoo-bin module uninstall -d A M
odoo-bin -d A -i M --http-port=18319 --stop-after-init --no-http
odoo-bin -d A --test-tags /M --http-port=18315 --stop-after-init --no-http
python -X utf8 -u .test/edge.py
python .test/audit.py upgrade
```

The .test paths identify temporary verification tools removed at cleanup. The permanent customer checksum check runs as python tests/check_delivery.py without a ZIP. For an archive repeat, put exactly the paths from SHA256SUMS below one directory named for the technical module, then pass the ZIP path as the first argument. Use only standard addons and the extraction parent as module roots.

Database C installed the extracted files on a clean accounting database. After the translation and denied-download corrections, uninstall and install from the rebuilt archive also succeeded there. The registry had 19 modules, version 20.0.3.0.0 installed and zero batches. The source tree was outside the configured addons path.

Database A contained a separate standard entry before installation. A later import created batch 112 and move 59. Before removal there were two claims and two trace fields. Uninstall eliminated the batch and registry tables, inline file and trace fields. Both the original move 1 with lines 1/2 and the imported move 59 with lines 113/114 retained their IDs, references and opposite balances of 10 throughout. Reinstall restored both tables and both fields with zero batches. Historical duplicate protection is lost on removal.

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

SHA256SUMS identifies the 29 customer files. Syntax compilation covered production and test Python. The temporary verification archive used a single addon root and a positive inclusion list. CRC, traversal, extraction and byte comparisons succeeded. All eight PNGs decoded and the HTML image paths resolved. README, LICENSE and COPYRIGHT are included. Tests and internal evidence remain in development only. Final verification archive SHA-256 was 48027ea83fe2de603b42db93293efcf9ed423c92c2b8ca1d240e1a05c797db0e. No customer ZIP is supplied.

The local Odoo LICENSE covers Community and account under LGPLv3. The addon depends on unmodified installed libraries, including openpyxl (MIT), lxml (BSD-3-Clause) and the Odoo PostgreSQL driver (LGPL with exceptions). No dependency source, binaries or fonts are redistributed. Original vector shapes and system-rendered Arial text were rasterized in Edge. The UI images show installed Community software with synthetic data. OPL-1 text and publisher copyright are included. This is a technical licensing review, not legal clearance.

The [Odoo vendor guidelines](https://apps.odoo.com/apps/vendor-guidelines) allow USD, OPL-1 and mailto links. The specified 34-character product name exceeds the suggested 25 characters. Retained by request. No separate approved store design prompt was identified. The store presentation follows the supplied provisional direction. Confirm branding and name before submission.

## Scenario trace

TEST_METHODS.csv lists the individual methods. Scenario identifiers are logical coverage, not independent executions. These mappings retain the earlier numbering overlap. The initial install-and-test invocation was interrupted after 41 starts. The repeat on A without -i or -u completed all 91 addon methods. Odoo reported 93 total including web tests. The interrupted run is excluded. The translation changes bind the reconciliation error to the current environment and expose template guidance for extraction.

After reinstall, the suite gained test_company_currency_drafts (JPY 100 and KWD 10.125), test_151_menu_visibility and test_sales_journal_blocked. The first 94-method run passed but produced HTTP warnings for denied downloads. The controller now raises the standard 404. The final rerun completed at 16:26:29 UTC with **94 addon methods passed, 0 failures, 0 errors and 0 skips**. All 94 definitions matched logged method starts. Odoo reported 96 tests overall including two web tests. The only remaining warning was the unrelated optional mail renderer. Browser captures and concurrency measurements precede these message and 404 handling changes. No view or accounting behavior changed afterward. The final archive was re-created and installed from its isolated extraction. The final authenticated download tests verified the changed controller.

| Scenarios | Verification |
|---|---|
|T01–57|Numbered test_parser and test_workflow methods, including malformed inputs, source precision, controls, permissions and corrections|
|Original T58–65|Partner maturity, precision, authenticated downloads, workbook validation, manager isolation, archived account, ambiguous partner and package checks in those same files|
|T58–72|TestAtomic.test_58_72_drafts checks journal, date, accounts, labels, refs, partner, maturity, amounts, aggregation, drafts, no payments and no reconciliation|
|T73–78|test_73_74_extra and test_75_78_invalid check reconciliation, missing validation, changed inputs, forgery and staged changes|
|T79–83|Numbered journal, account, lock, duplicate and currency preflight tests|
|T84–94|test_84_87_92_94_duplicates, test_88_company and test_89_91_correction cover replay, reservations, company separation and recovery|
|T95–101|test_95_101_rollback and test_technical_rollback check savepoint recovery and sanitization|
|T102–108|Independent PostgreSQL workers described above|
|T109–122|test_109_122_permissions, test_untrusted_context and test_native_import_state check effective access, protected metadata and context|
|T123–131|test_123_131_lifecycle, test_cancel_preserves_reference and trace fields in Edge|
|T132|Original parser, workflow and HTTP regression methods|
|T133–138|check_delivery.py, fresh install C and seeded upgrade U|
|T139–142|test_60_downloads, test_141_inline_evidence and test_142_all_columns. No attachment stores the source. A separate attachment could neither replace nor erase it.|
|T143–145|test_143_increment, the maximum workload, test_145_structure, test_xlsx_precision and test_57_no_moves|
|T146–147|test_123_131_lifecycle posts with standard rights and creates an unlinked reversal|
|T148–151|Edge walkthrough and role checks, including the manager list, owner actions and restricted navigation|
|T152–156|Asset and checksum verifier, README review, C extracted installation, A removal and reinstall, source inclusion and credential review|
|T157|Acceptance matrix and gates below|

Global company and accounting rules intersect with preparer or manager permissions. Managers can see other owners' batches only in their authorized companies. Validation elevates only derived detail creation/deletion and generic conflict detection. The engine reserves and links claims and records failure details under elevation after batch authorization. Move deletion and company checks inspect hidden claims for integrity. Move creation runs as the authorized user. The public source field is inline and protected by those same batch rules. The audit record is not immutable against administrators.

## Acceptance criteria

| ID | Scope | File | Method or view | Scenario | Observation or boundary | Result |
|---|---|---|---|---|---|---|
|AC-01|Install on Community|__manifest__.py|depends, data|T134,154|Clean database C|PASS|
|AC-02|Templates|services/exports.py|template|T01–04,60|Both downloads in Edge|PASS|
|AC-03|Excel|services/file_parser.py|_excel|T02,61,145|Company codes substituted|PASS|
|AC-04|CSV|services/file_parser.py|_csv|T01,03,04|Demo|PASS|
|AC-05|Grouping|services/validation.py|validate|T18,30|Nonadjacent rows|PASS|
|AC-06|Multiple journals|services/validation.py|validate|T17,58–72|SAL, EXP, ADJ|PASS|
|AC-07|Company accounts|services/validation.py|_index|T20,22,63,80|Active company|PASS|
|AC-08|Journal eligibility|services/validation.py|validate|T19,79,83 and sales journal|General only|PASS|
|AC-09|Dates and locks|models/engine.py|_preflight|T13,31,81|Lock after validation|PASS|
|AC-10|One positive side|services/validation.py|validate|T23–27|Blank opposite side|PASS|
|AC-11|Increment precision|services/validation.py|amount|T27,59,143|JPY and KWD drafts, .05 increment check|PASS|
|AC-12|Balance by entry|services/validation.py|validate|T28–29|Offsetting errors|PASS|
|AC-13|Count controls|models/batch.py|action_validate|T33–35,38|Missing balanced entry|PASS|
|AC-14|Amount controls|services/validation.py|validate|T36–37|500 mismatch|PASS|
|AC-15|Journal summary|views/batch.xml|batch_form|T39,58–72|controls.png|PASS|
|AC-16|Internal duplicates|services/validation.py|validate|T41–43|Trim and case|PASS|
|AC-17|Ledger references|services/validation.py|_existing|T44,82|Visible records|PASS|
|AC-18|File replay|models/registry.py|_file|T84–87,138|Renamed CSV|PASS|
|AC-19|Row diagnostics|services/exports.py|report|T40,60,142|issues.png|PASS|
|AC-20|Correction|models/batch.py|write, action_validate|T55–56,89–91|Same batch|PASS|
|AC-21|Draft creation|models/engine.py|_drafts|T58–72|drafts.png|PASS|
|AC-22|Rollback|models/engine.py|action_import_entries|T73–74,95–101|First, middle, final and technical failures|PASS|
|AC-23|Concurrent claims|models/engine.py|_claim|T102–108|Independent connections|PASS|
|AC-24|Evidence|models/batch.py|_editable|T50–56,141|Inline source|PASS|
|AC-25|Traceability|models/registry.py|_compute_import|T123–131|Move identity and reversal|PASS|
|AC-26|Access and isolation|security/ir.access.csv|company, owner and manager domains|T46–50,109–122|Different-company RPC and HTTP|PASS|
|AC-27|Unsafe inputs|services/file_parser.py|_check_package|T05–15,65,145|Bounded fixtures|PASS|
|AC-28|Lifecycle and regression|__manifest__.py|version, data|T134–138,154–155|Disposable databases|PASS|

## Release safeguards

| Gate | Result | Evidence |
|---|---|---|
|01 Requirements|PASS|28 acceptance rows and scenario mapping through T157|
|02 Workflow|PASS|Batch 16, original controls and ledger join|
|03 Real UI|PASS|Edge desktop workflow and smaller viewport rendering|
|04 Security|PASS|Role, menu, context, ORM, native import, RPC, inline source and HTTP tests|
|05 Company isolation|PASS|Restricted browser session, authorized multi-company user and currency fixtures|
|06 Upgrade|PASS|U preserved original import, ledger and identities|
|07 Regression|PASS|94 methods plus separate concurrent transactions|
|08 Usability|PASS|Templates, correction, CSV diagnostics, summary and review|
|09 Support|PASS|README setup, troubleshooting, removal policy and support address|
|10 Licensing|PASS|Technical dependency, artwork and license review above|
|11 Package|PASS|29 paths, archive hash, isolation and installation on C|
|12 Evidence|PASS|Release record, method results and source checksums|

## Decision

DONE — READY TO PUBLISH

No critical functional failures remain. The name length advisory and provisional visual direction are disclosed above. The listing was not submitted to the store. The optional mail warning is unrelated to the importer. Batch-level issues display row 0 in the interface and an empty row in the CSV. Browser checks covered a small demo. The large workload requires an adequate synchronous request budget. No other posting flows are bound by this module's duplicate policy.

The temporary ZIP, extracted copy, logs, harnesses, sessions and Python caches were removed. The checksum verifier passed again afterward. Automatic approval review blocked the combined database and filesystem cleanup by policy. File cleanup succeeded in narrower operations. The three disposable PostgreSQL databases from this run (gt162_final_92164_clean, gt162_final_92164_existing and gt162_final_92164_upgrade) remain, along with three pre-existing test databases. Their backing files remain in .test/data/filestore to avoid breaking those databases. Exclude the entire .test directory. Only paths in SHA256SUMS belong in the commercial package.
