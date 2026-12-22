from collections import defaultdict
from datetime import date
from decimal import Decimal
import hashlib
import re

from .file_parser import InvalidFile, parse

CONTROLS = ('entries', 'rows', 'debit', 'credit')
SIDES = ('debit', 'credit')


def amount(text, currency):
    if not re.fullmatch(r'[0-9]{1,16}(?:\.[0-9]{1,12})?', text):
        raise ValueError
    value = Decimal(text)
    step = Decimal(str(currency.rounding))
    if value > step * 10**13 or value % step or Decimal(str(float(value))) != value:
        raise ValueError
    return value


def _index(model, field, keys, domain):
    index = defaultdict(list)
    for record in model.search(domain + [(field, 'in', sorted(keys - {''}))]):
        if record[field] in keys:
            index[record[field]].append(record)
    return index


def _existing(batch, references):
    # Page only authorized references in candidate journals. Python casefold
    # and strip have different Unicode semantics from SQL lower/btrim.
    moves = batch.env['account.move'].with_context(active_test=False)
    domain = [('company_id', '=', batch.company_id.id),
              ('journal_id', 'in', list({key[0] for key in references})), ('ref', '!=', False)]
    last = 0
    while references:
        page = moves.search_read(domain + [('id', '>', last)], ['journal_id', 'ref'],
                                 order='id', limit=2000, load=None)
        if not page:
            break
        for move in page:
            key = (move['journal_id'], move['ref'].strip().casefold())
            if key in references:
                yield references.pop(key)
        last = page[-1]['id']


def validate(batch, data):
    company = batch.company_id
    currency = company.currency_id
    env = batch.env
    _ = env._
    issues, lines, summaries = [], [], []
    groups = defaultdict(list)
    journals = defaultdict(list)
    totals = dict.fromkeys(SIDES, Decimal(0))
    result = {}

    def issue(code, field, message, line=None, expected='', actual=''):
        issues.append(dict(code=code, field_name=field, message=message,
                           row_number=line['row_number'] if line else False,
                           entry_id=line['entry_id'] if line else False,
                           expected=str(expected)[:240], actual=str(actual)[:240]))
        if line:
            line['errors'] = ', '.join(filter(None, [line.get('errors'), code]))

    expected = {k: Decimal(str(batch['expected_' + k])) for k in CONTROLS}
    for k, value in expected.items():
        if value <= 0:
            issue('positive_control', k, _("Enter a positive independent control."), actual=value)
    if expected['debit'] != expected['credit']:
        issue('expected_balance', 'credit', _("Expected credit must equal expected debit."),
              expected=expected['debit'], actual=expected['credit'])
    try:
        source = parse(batch.filename or '', data)
    except InvalidFile as exc:
        issue(exc.code, 'source', env._(exc.args[0]))
        return result, lines, summaries, issues

    def keys(field):
        return {raw[field].strip() for _, raw in source}

    own = [('company_id', '=', company.id)]
    indexes = {
        'journal_code': _index(env['account.journal'], 'code', keys('journal_code'), own),
        'account_code': _index(env['account.account'], 'code', keys('account_code'),
                               [('company_ids', 'in', [company.id])]),
        'partner_reference': _index(env['res.partner'], 'ref', keys('partner_reference'),
                                    [('company_id', 'in', [False, company.id])]),
    }
    locks = {}
    for number, raw in source:
        row = {k: v.strip() for k, v in raw.items()}
        line = dict(raw=raw, row_number=number, amounts_valid=True,
                    **{k: row[k] for k in ('entry_id', 'journal_code', 'account_code', 'partner_reference', 'label')})
        line['reference'] = raw['reference']
        lines.append(line)
        journals[row['journal_code']].append(line)
        if row['entry_id']:
            groups[row['entry_id']].append(line)
        for key in ('entry_id', 'journal_code', 'reference', 'account_code', 'label'):
            if not row[key]:
                issue('required', key, _("Fill this required cell."), line)
        for key in ('accounting_date', 'due_date'):
            if key == 'due_date' and not row[key]:
                continue
            try:
                if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', row[key]):
                    raise ValueError
                line[key] = date.fromisoformat(row[key])
            except ValueError:
                issue('date', key, _("Use a valid YYYY-MM-DD date."), line, actual=row[key])
        for key, target in [('journal_code', 'journal'), ('account_code', 'account'),
                            ('partner_reference', 'partner')]:
            if not row[key]:
                continue
            matches = indexes[key][row[key]]
            if len(matches) != 1:
                issue(target + ('_ambiguous' if matches else '_missing'), key,
                      (_("More than one match. Use a unique active code or reference.") if matches else
                       {"account": _("Account code was not found. Check the active company chart."),
                        "journal": _("Journal was not found. Check the company and journal code."),
                        "partner": _("Partner was not found. Check the exact partner reference.")}[target]), line, actual=row[key])
                continue
            record = matches[0]
            line[target + '_id'] = record.id
            if target == 'partner':
                continue
            if record.currency_id and record.currency_id != currency:
                issue(target + '_currency', key, _("Choose a company-currency record."), line)
            if target == 'journal':
                if record.type != 'general':
                    issue('journal_type', key, _("Choose a miscellaneous journal."), line)
                elif line.get('accounting_date'):
                    if record.id not in locks:
                        locks[record.id] = company._get_user_fiscal_lock_date(record)
                    if line['accounting_date'] <= locks[record.id]:
                        issue('locked', 'accounting_date', _("Choose a date after the applicable lock."),
                              line, '> ' + str(locks[record.id]), row['accounting_date'])
            elif record.account_type == 'off_balance':
                issue('off_balance', key, _("Off-balance accounts are unsupported."), line)
            elif record.account_type in ('asset_receivable', 'liability_payable'):
                for required in ('partner_reference', 'due_date'):
                    if not row[required]:
                        issue('maturity_required', required, _("Supply partner and maturity for this account."), line)
        for side in SIDES:
            try:
                line[side] = amount(row[side] or '0', currency)
                totals[side] += line[side]
            except ValueError:
                line['amounts_valid'] = False
                issue('amount', side, _("Use a nonnegative decimal in currency increments of %s.", currency.rounding),
                      line, actual=row[side])
        if line['amounts_valid'] and bool(line['debit']) == bool(line['credit']):
            line['amounts_valid'] = False
            issue('one_side', 'debit', _("Enter a positive amount on exactly one side."), line)

    references = {}
    for items in groups.values():
        first = items[0]
        first['entry_items'] = len(items)
        if len(items) < 2:
            issue('items', 'entry_id', _("At least two journal items are required."), first)
        for item in items[1:]:
            for key in ('journal_code', 'accounting_date', 'reference'):
                if str(item.get(key)).strip() != str(first.get(key)).strip():
                    issue('metadata', key, _("Keep journal, date and reference consistent within an entry."), item,
                          first.get(key), item.get(key))
        if len(items) >= 2 and all(i['amounts_valid'] for i in items):
            debit, credit = (sum(i[k] for i in items) for k in SIDES)
            if max(debit, credit) <= Decimal(str(currency.rounding)) * 10**13:
                first.update(entry_debit=debit, entry_credit=credit, entry_complete=True)
            if debit != credit:
                issue('entry_balance', 'credit', _("Entry credit must equal debit."), first, debit, credit)
        ref = first['reference'].strip().casefold()
        if ref and first.get('journal_id'):
            key = (first['journal_id'], ref)
            if key in references:
                issue('duplicate', 'reference', _("Another source entry uses this journal reference."), first)
            else:
                references[key] = first
    for line in _existing(batch, references):
        issue('existing', 'reference', _("This journal reference is already in use."), line)

    # Only return generic conflicts, even for a different owner's claims.
    registry = env['gt.journal.import.registry'].sudo()
    if registry.search_count(own + [('fingerprint', '=', hashlib.sha256(data).hexdigest())], limit=1):
        issue('file_used', 'source', _("This file has already been imported."))
    if references:
        claims = registry.search(own + [('journal_id', 'in', list({k[0] for k in references})),
                                        ('normalized', 'in', list({k[1] for k in references}))])
        for claim in claims:
            if line := references.get((claim.journal_id.id, claim.normalized)):
                issue('claimed', 'reference', _("This journal reference was already imported."), line)

    complete = all(i['amounts_valid'] for i in lines)
    if max(totals.values()) > Decimal(str(currency.rounding)) * 10**13:
        issue('range', 'source', _("Batch totals exceed the supported range."))
        complete = False
    result['totals_complete'] = complete
    result['counts_complete'] = all(i['entry_id'] for i in lines)
    actual = dict(entries=len(groups), rows=len(lines))
    if complete:
        actual.update(totals)
    for k, value in actual.items():
        result['actual_' + k] = value
        result[k + '_difference'] = value - expected[k]
        if value != expected[k]:
            issue('control_' + k, k, _("Source total differs from the independent control."),
                  expected=expected[k], actual=value)
    for code, items in journals.items():
        summary = dict(journal_code=code, entries=len({i['entry_id'] for i in items if i['entry_id']}),
                       items=len(items), complete=complete and all(i['entry_id'] for i in items))
        if summary['complete']:
            summary.update({side: sum(i[side] for i in items) for side in SIDES})
            summary['difference'] = summary['debit'] - summary['credit']
        summaries.append(summary)
    return result, lines, summaries, issues

