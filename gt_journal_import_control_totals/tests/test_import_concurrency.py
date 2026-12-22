"""Run in Odoo shell only on disposable gt162_disposable_* databases. Uses real commits."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import perf_counter
from uuid import uuid4

from odoo import api, Command
from odoo.exceptions import UserError
from odoo.tools.binary import BinaryBytes

BATCH = 'gt.journal.import.batch'


def run(env, benchmark=False):
    if not env.cr.dbname.startswith(('gt162_disposable_', 'gt162_p2_')):
        raise RuntimeError('Disposable test database required')
    tag = uuid4().hex[:8]
    co = env['res.company'].create(dict(name='Race ' + tag, currency_id=env.ref('base.USD').id))
    company = co.id
    ctx = dict(allowed_company_ids=[company])
    groups = [env.ref(g).id for g in ('base.group_user', 'account.group_account_user',
                                      'gt_journal_import_control_totals.group_accountant')]
    user = env['res.users'].with_context(no_reset_password=True).create(dict(
        name=tag, login=tag, company_id=company, company_ids=[Command.set([company])],
        group_ids=[Command.set(groups)]))
    uid = user.id
    manager = env['res.users'].with_context(no_reset_password=True).create(dict(
        name='Manager ' + tag, login='mgr' + tag, company_id=company, company_ids=[Command.set([company])],
        group_ids=[Command.set(groups + [env.ref('gt_journal_import_control_totals.group_manager').id])]))
    manager_id = manager.id
    journal = env['account.journal'].with_company(co).create(
        dict(name='Race', code='GT01', company_id=company, type='general'))
    for code in ('001200', '001201'):
        env['account.account'].with_company(co).create(dict(
            name=code, code=code, company_ids=[Command.set([company])], account_type='expense'))
    env.cr.commit()

    def fixture(prefix, n=1, label='Item'):
        data = 'entry_id,journal_code,accounting_date,reference,account_code,label,debit,credit\n'
        data += ''.join(f'{i},GT01,2026-01-15,{prefix}{i},00120{side},{label},{amount}\n'
                        for i in range(n) for side, amount in enumerate(('10,', ',10')))
        batch = env[BATCH].with_user(uid).with_context(ctx).create(dict(
            source=BinaryBytes(data.encode()), filename='race.csv', expected_rows=n*2,
            expected_entries=n, expected_debit=n*10, expected_credit=n*10))
        start = perf_counter()
        batch.action_validate()
        assert batch.state == 'validated', batch.issue_ids.mapped('code')
        elapsed = perf_counter() - start
        env.cr.commit()
        return batch, elapsed

    if benchmark:
        for n in (10, 100, 500, 5000):
            batch, validation = fixture(str(n) + '-', n)
            start = perf_counter()
            batch.action_import_entries()
            env.cr.commit()
            elapsed = perf_counter() - start
            assert batch.state == 'imported' and batch.imported_rows == n*2, batch.failure
            print(f'{n} entries {n*2} rows validation={validation:.3f}s import+commit={elapsed:.3f}s', flush=True)
        return

    registry = env.registry
    for case in range(102, 108):
        left = fixture(str(case))[0].id
        right = left
        if case in (103, 104, 105):
            right = fixture(str(case) if case != 105 else 'other',
                            label='Different' if case == 104 else 'Item')[0].id
        ready = Barrier(2, timeout=30)

        def worker(second):
            with registry.cursor() as cr:
                actor = manager_id if second else uid
                record = api.Environment(cr, actor, ctx)[BATCH].browse(right if second else left)
                assert record.state == 'validated'
                cr.execute('SELECT pg_backend_pid()')
                pid = cr.fetchone()[0]
                ready.wait()
                try:
                    if second and case == 106:
                        updated = record.source.content.replace(b'Item', b'Changed')
                        record.write(dict(source=BinaryBytes(updated), expected_rows=3))
                    elif second and case == 107:
                        record.action_validate()
                    else:
                        record.action_import_entries()
                    cr.commit()
                    return pid, record.state, record.failure
                except UserError as exc:
                    cr.rollback()
                    assert 'Batch in use' in str(exc), exc
                    return pid, 'busy', None

        with ThreadPoolExecutor(2) as pool:
            outcome = list(pool.map(worker, [False, True]))
        assert outcome[0][0] != outcome[1][0]
        env.cr.rollback()
        batches = env[BATCH].with_user(uid).with_context(ctx).browse(list({left, right}))
        if case >= 106 and batches.state != 'imported':
            if case == 106:
                assert batches.state == 'draft' and not batches.snapshot
                assert b'Changed' in batches.source.content
                batches.expected_rows = 2
                batches.action_validate()
            batches.with_user(uid).with_context(ctx).action_import_entries()
            env.cr.commit()
        count = 2 if case == 105 else 1
        print(case, outcome, batches.mapped('state'), flush=True)
        assert len(batches.filtered(lambda b: b.state == 'imported')) == count
        assert len(batches.claim_ids) == 2*count and len(batches.claim_ids.move_id) == count
        if case == 106:
            label = 'Changed' if b'Changed' in batches.source.content else 'Item'
            assert set(batches.claim_ids.move_id.line_ids.mapped('name')) == {label}
        if case in (103, 104):
            assert any('claimed' in (failure or '') for _, _, failure in outcome), outcome
    assert env['account.move'].search_count([('journal_id', '=', journal.id)]) == 7
    print('T102-T108 passed', flush=True)
