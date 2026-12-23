"""Load lists from QuickBooks and post checked records, with logging."""
import datetime as _dt
from decimal import Decimal

from . import qbxml, storage
from .records import KINDS, Lists, describe
from .util import show_date


def load_lists(qb):
    """qb: an open QBConnection (or anything with .send(xml) and .file_name)."""
    answer = qb.send(qbxml.envelope(*qbxml.lists_query(), on_error="continueOnError"))
    rs = qbxml.parse_response(answer)
    bad = [r for r in rs if not r.ok]
    if bad:
        raise qbxml.QBError(bad[0].code, f"{bad[0].tag}: {bad[0].message}")
    lists = Lists(file_path=getattr(qb, "file_name", ""))
    return qbxml.fill_lists(lists, rs)


def open_bills(qb, vendor):
    req = qbxml.open_bills_query(vendor)
    rs = qbxml.parse_response(qb.send(qbxml.envelope(req)))[0]
    if not rs.ok:
        raise qbxml.QBError(rs.code, rs.message, req)
    return qbxml.read_open_bills(rs)


def resolve_bills(qb, record):
    """Bill payments given by Bill Ref No: find the open bill's TxnID."""
    need = [b for b in record["bills"] if not b.get("txn_id")]
    if not need:
        return record
    bills = open_bills(qb, record["vendor"])
    by_ref = {}
    for b in bills:
        by_ref.setdefault(b["ref"].strip().lower(), []).append(b)
    problems = []
    for b in need:
        found = by_ref.get(b["bill_ref"].strip().lower(), [])
        if not found:
            problems.append(f"No unpaid bill with Ref No '{b['bill_ref']}' for vendor '{record['vendor']}'")
        elif len(found) > 1:
            problems.append(f"More than one unpaid bill with Ref No '{b['bill_ref']}' for "
                            f"'{record['vendor']}'; pay it from the Pay Bills screen instead")
        else:
            open_amt = Decimal(found[0]["open_amount"] or "0")
            if b["amount"] + (b.get("discount") or 0) > open_amt:
                problems.append(f"Bill '{b['bill_ref']}' has only {open_amt:,.2f} unpaid, "
                                f"cannot pay {b['amount'] + (b.get('discount') or 0):,.2f}")
            b["txn_id"] = found[0]["txn_id"]
    if problems:
        raise qbxml.QBError("-", "\n".join(problems))
    return record


def check_bill_amounts(qb, record):
    """Before paying: every bill must still be unpaid, payment + discount must fit in the bill,
    and when the voucher gives the bill amount, QuickBooks' bill must have the same amount."""
    ids = [b["txn_id"] for b in record["bills"] if b.get("txn_id")]
    if not ids:
        return record
    req = qbxml.bills_by_id_query(ids)
    rs = qbxml.parse_response(qb.send(qbxml.envelope(req)))[0]
    if not rs.ok:
        raise qbxml.QBError(rs.code, rs.message, req)
    found = {b["txn_id"]: b for b in qbxml.read_open_bills(rs)}
    problems = []
    for b in record["bills"]:
        name = b.get("bill_ref") or b["txn_id"]
        q = found.get(b["txn_id"])
        if q is None:
            problems.append(f"Bill '{name}' not found in QuickBooks")
            continue
        due = Decimal(q["amount_due"] or "0")
        if q.get("is_paid"):
            problems.append(f"Bill '{q['ref'] or name}' is already paid in QuickBooks")
        if b.get("bill_amount") is not None and b["bill_amount"] != due:
            problems.append(f"Amount differs: bill '{q['ref'] or name}' is {due:,.2f} in QuickBooks "
                            f"but {b['bill_amount']:,.2f} on the payment voucher")
        elif b["amount"] + (b.get("discount") or 0) > due:
            problems.append(f"Bill '{q['ref'] or name}' is {due:,.2f}; payment {b['amount']:,.2f} + "
                            f"discount {(b.get('discount') or 0):,.2f} is more than the bill")
    if problems:
        raise qbxml.QBError("-", "\n".join(problems))
    return record


def _ref_key(ref):
    ref = (ref or "").strip().lower()
    return ref.lstrip("0") or ref


def _classes(record):
    return {(ln.get("cls") or "").strip().lower() for ln in record["lines"]} - {""}


def _same_branch(a, b):
    """Bills of two branches may carry the same number; without a class they count as the same."""
    return not a or not b or bool(a & b)


def find_duplicates(qb, bills):
    """Before entering bills: which are already in QuickBooks (or twice in this request)?
    Same vendor, branch (class) and Ref No with the same date or the same amount; a bill without
    Ref No: same vendor, branch, date and amount. Returns {position in bills: reason}."""
    out, seen, look = {}, {}, []
    for n, r in enumerate(bills):
        if r.get("allow_duplicate"):
            continue
        ref, cls = _ref_key(r.get("ref")), _classes(r)
        key = (r["vendor"].strip().lower(), ref)
        for m in seen.get(key, []):
            o = bills[m]
            same = (o["date"] == r["date"], o["total"] == r["total"])
            if _same_branch(cls, _classes(o)) and (any(same) if ref else all(same)):
                out[n] = "Same bill is twice in this request; entered once only"
                break
        seen.setdefault(key, []).append(n)
        if n not in out:
            look.append(n)
    if not look:
        return out
    days = [_dt.date.fromisoformat(bills[n]["date"]) for n in look]
    span = _dt.timedelta(days=45)
    names = sorted({bills[n]["vendor"] for n in look})
    old = {}
    for i in range(0, len(names), 40):
        rs = _ask(qb, qbxml.bills_of_vendors_query(names[i:i + 40], (min(days) - span).isoformat(),
                                                   (max(days) + span).isoformat()))
        for b in rs.rets:
            t = lambda tag, d="": qbxml.txt(b, tag, d)
            old.setdefault((t("VendorRef/FullName").strip().lower(), _ref_key(t("RefNumber"))), []).append(
                {"id": t("TxnID"), "date": t("TxnDate"), "amount": Decimal(t("AmountDue", "0")),
                 "ref": t("RefNumber"), "paid": t("IsPaid").lower() == "true"})
    hits = {}
    for n in look:
        r = bills[n]
        ref = _ref_key(r.get("ref"))
        for o in old.get((r["vendor"].strip().lower(), ref), []):
            same = (o["date"] == r["date"], o["amount"] == r["total"])
            if any(same) if ref else all(same):
                hits.setdefault(n, []).append(o)
    ids, classes = sorted({o["id"] for v in hits.values() for o in v}), {}
    for i in range(0, len(ids), 50):
        for b in _ask(qb, qbxml.bill_classes_query(ids[i:i + 50])).rets:
            classes[qbxml.txt(b, "TxnID")] = {
                qbxml.txt(ln, "ClassRef/FullName").strip().lower()
                for tag in ("ItemLineRet", "ExpenseLineRet") for ln in b.iter(tag)} - {""}
    for n, v in hits.items():
        for o in v:
            if _same_branch(_classes(bills[n]), classes.get(o["id"], set())):
                out[n] = (f"Already in QuickBooks: bill {o['ref'] or '(no number)'} of {show_date(o['date'])}, "
                          f"{o['amount']:,.2f}, {'paid' if o['paid'] else 'unpaid'} (TxnID {o['id']}). Not entered again")
                break
    return out


def _ask(qb, req):
    rs = qbxml.parse_response(qb.send(qbxml.envelope(req)))[0]
    if not rs.ok:
        raise qbxml.QBError(rs.code, rs.message, req)
    return rs


def post_all(qb, batches, company, source, report=lambda m: None, started=lambda: None):
    """Post a list of checked batches in order, on one connection. Bills are first checked for double
    entry; a payment in the same request finds its bill by vendor + Ref No, and is not posted if
    that bill was refused. Afterwards the new bills are read back (batch.verified)."""
    bills = [b for b in batches if b.record["kind"] == "bill"]
    if bills:
        report("Checking for bills already in QuickBooks\u2026")
        dup = find_duplicates(qb, [b.record for b in bills])
        dup = {id(bills[n]): why for n, why in dup.items()}
    else:
        dup = {}
    started()
    new = {}            # (vendor, ref) -> TxnIDs entered now, None = refused
    for i, b in enumerate(batches, 1):
        report(f"Posting {i} of {len(batches)}\u2026")
        r = b.record
        key = (r["vendor"].strip().lower(), (r.get("ref") or "").strip().lower()) if r["kind"] == "bill" else None
        try:
            if id(b) in dup:
                name, party, amount = describe(r)
                storage.log(company, KINDS["bill"], name, party, show_date(r["date"]), amount, "Rejected", "",
                            dup[id(b)], source)
                raise qbxml.QBError("-", dup[id(b)])
            if r["kind"] == "paybill":
                _link_new_bills(r, new)
            b.result = post(qb, r, company, source)
            b.status = "Added"
            if key:
                new.setdefault(key, []).append(b.result)
        except qbxml.QBError as e:
            b.status, b.result = "Rejected", e.message
            if key:
                new.setdefault(key, []).append(None)
    _read_back(qb, [b for b in bills if b.status == "Added"], report)


def _link_new_bills(record, new):
    for x in record["bills"]:
        if x.get("txn_id"):
            continue
        ids = new.get((record["vendor"].strip().lower(), (x["bill_ref"] or "").strip().lower()))
        if ids is None:
            continue                    # not in this request: looked up among the open bills
        if None in ids:
            raise qbxml.QBError("-", f"Not paid: bill '{x['bill_ref']}' in this request was not entered")
        if len(ids) > 1:
            raise qbxml.QBError("-", f"Not paid: {len(ids)} bills '{x['bill_ref']}' in this request; "
                                     "pay them by txn_id")
        x["txn_id"] = ids[0]


def _read_back(qb, done, report):
    """Amount and paid status of the bills just entered, as QuickBooks now shows them."""
    try:
        for i in range(0, len(done), 100):
            report("Checking the new bills in QuickBooks\u2026")
            rs = _ask(qb, qbxml.bills_by_id_query([b.result for b in done[i:i + 100]]))
            got = {x["txn_id"]: x for x in qbxml.read_open_bills(rs)}
            for b in done[i:i + 100]:
                x = got.get(b.result)
                b.verified = {"found": x is not None}
                if x:
                    b.verified.update(amount=x["amount_due"], paid=x["is_paid"],
                                      ok=Decimal(x["amount_due"]) == b.record["total"])
    except Exception:
        pass                            # only an extra check; the entries themselves are saved


def check_paybill_bank(qb, record):
    """Before moving a bill payment to another bank: it must exist, still be in from_bank,
    and (when given) have the expected amount. Fills in the EditSequence QuickBooks needs."""
    req = qbxml.billpay_by_id_query(record["txn_id"])
    rs = qbxml.parse_response(qb.send(qbxml.envelope(req)))[0]
    if not rs.ok:
        raise qbxml.QBError(rs.code, rs.message, req)
    cur = qbxml.read_billpay(rs)
    if cur is None:
        raise qbxml.QBError("-", f"Bill payment {record['txn_id']} not found in QuickBooks")
    problems = []
    if cur["bank"].strip().lower() == record["to_bank"].strip().lower():
        problems.append(f"Already in '{cur['bank']}', nothing to change")
    elif cur["bank"].strip().lower() != record["from_bank"].strip().lower():
        problems.append(f"Payment is in '{cur['bank']}' in QuickBooks, not '{record['from_bank']}'")
    if record.get("amount") is not None and Decimal(cur["amount"] or "0") != record["amount"]:
        problems.append(f"Payment is {Decimal(cur['amount'] or '0'):,.2f} in QuickBooks, "
                        f"not {record['amount']:,.2f}")
    if problems:
        raise qbxml.QBError("-", "\n".join(problems))
    record["edit_seq"] = cur["edit_seq"]
    if not record.get("vendor"):
        record["vendor"] = cur["vendor"]
    return record


def check_bill_delete(qb, record):
    """Before deleting a bill: it must exist, belong to the vendor, have the same Ref No and amount,
    and have nothing applied to it (no payment, discount or credit)."""
    req = qbxml.bill_for_delete_query(record["txn_id"])
    rs = qbxml.parse_response(qb.send(qbxml.envelope(req)))[0]
    if not rs.ok:
        raise qbxml.QBError(rs.code, rs.message, req)
    cur = qbxml.read_bill_for_delete(rs)
    if cur is None:
        raise qbxml.QBError("-", f"Bill {record['txn_id']} not found in QuickBooks (already deleted?)")
    problems = []
    if cur["vendor"].strip().lower() != record["vendor"].strip().lower():
        problems.append(f"Bill is for '{cur['vendor']}' in QuickBooks, not '{record['vendor']}'")
    if record.get("ref") and cur["ref"].strip().lower() != record["ref"].strip().lower():
        problems.append(f"Bill Ref No is '{cur['ref']}' in QuickBooks, not '{record['ref']}'")
    due = Decimal(cur["amount_due"] or "0")
    if due != record["amount"]:
        problems.append(f"Bill is {due:,.2f} in QuickBooks, not {record['amount']:,.2f}")
    # OpenAmount is not used: QuickBooks 2015 can report the vendor's whole balance there
    if cur["is_paid"] or cur["linked"]:
        problems.append("Bill has a payment or credit applied (" + (", ".join(cur["linked"]) or "paid")
                        + "); not deleted")
    if problems:
        raise qbxml.QBError("-", "\n".join(problems))
    return record



def check_bill_item(qb, record):
    """Before changing the item: bill must match vendor, Ref No and amount, and have the from_item.
    Fills in the EditSequence and all the item lines (unchanged lines are sent back by ID)."""
    req = qbxml.bill_lines_query(record["txn_id"])
    rs = qbxml.parse_response(qb.send(qbxml.envelope(req)))[0]
    if not rs.ok:
        raise qbxml.QBError(rs.code, rs.message, req)
    cur = qbxml.read_bill_lines(rs)
    if cur is None:
        raise qbxml.QBError("-", f"Bill {record['txn_id']} not found in QuickBooks")
    same = lambda a, b: a.strip().lower() == b.strip().lower()
    problems = []
    if not same(cur["vendor"], record["vendor"]):
        problems.append(f"Bill is for '{cur['vendor']}' in QuickBooks, not '{record['vendor']}'")
    if record.get("ref") and not same(cur["ref"], record["ref"]):
        problems.append(f"Bill Ref No is '{cur['ref']}' in QuickBooks, not '{record['ref']}'")
    due = Decimal(cur["amount_due"] or "0")
    if due != record["amount"]:
        problems.append(f"Bill is {due:,.2f} in QuickBooks, not {record['amount']:,.2f}")
    if cur["groups"]:
        problems.append("Bill has a group item; change it in QuickBooks")
    for l in cur["lines"]:
        l["change"] = same(l["item"], record["from_item"])
    if not any(l["change"] for l in cur["lines"]):
        problems.append(f"No line with item '{record['from_item']}' on this bill")
    if problems:
        raise qbxml.QBError("-", "\n".join(problems))
    record["edit_seq"], record["mod_lines"], record["was_paid"] = cur["edit_seq"], cur["lines"], cur["is_paid"]
    return record



def _amount_line(inv, line, problems):
    """The one invoice line whose amount is corrected to what the bank paid, and its new amount."""
    name = f"Invoice '{line['ref']}'"
    total = Decimal(inv["subtotal"] or "0")
    if line["invoice_amount"] != total:
        problems.append(f"{name} is {total:,.2f} in QuickBooks, not {line['invoice_amount']:,.2f}")
    elif Decimal(inv["balance"] or "0") != total or Decimal(inv["applied"] or "0"):
        problems.append(f"{name} already has a payment or credit applied; its amount was not changed")
    elif inv["groups"] or Decimal(inv["tax"] or "0"):
        problems.append(f"{name} has a group item or sales tax; change it in QuickBooks")
    else:
        hits = [l for l in inv["lines"] if Decimal(l["amount"] or "0")
                and (not line["item"] or l["item"].strip().lower() == line["item"].strip().lower())]
        if len(hits) != 1:
            problems.append(f"{name} has {len(hits)} matching lines with an amount; give the item of the one to change")
        else:
            new = Decimal(hits[0]["amount"]) + line["amount"] - total
            if new > 0:
                return hits[0]["line_id"], new
            problems.append(f"{name}: the line would become {new:,.2f}; not changed")
    return None


def check_receive_payment(qb, record):
    """Before receiving: every invoice must exist once for this customer and have enough balance.
    Everything is checked first; only then are invoice amounts corrected (when invoice_amount is given)."""
    req = qbxml.invoices_by_ref_query([i["ref"] for i in record["invoices"]])
    rs = qbxml.parse_response(qb.send(qbxml.envelope(req)))[0]
    if not rs.ok:
        raise qbxml.QBError(rs.code, rs.message, req)
    same = lambda a, b: a.strip().lower() == b.strip().lower()
    found = [q for q in qbxml.read_invoices(rs) if same(q["customer"], record["customer"])]
    problems, ar, fixes = [], set(), []
    for i in record["invoices"]:
        hits = [q for q in found if same(q["ref"], i["ref"])]
        if len(hits) != 1:
            problems.append(f"Invoice '{i['ref']}' of '{record['customer']}': "
                            + ("not found" if not hits else f"{len(hits)} invoices with this number"))
            continue
        inv = hits[0]
        bal = Decimal(inv["balance"] or "0")
        if i.get("invoice_amount") is not None and i["amount"] != bal:
            fix = _amount_line(inv, i, problems)
            if fix:
                fixes.append((i, inv) + fix)
        elif i["amount"] > bal:
            problems.append(f"Invoice '{i['ref']}' has {bal:,.2f} open, but {i['amount']:,.2f} was received")
        i["txn_id"] = inv["txn_id"]
        ar.add(inv["ar_account"])
    if len(ar) > 1:
        problems.append("The invoices are in different receivable accounts; receive them separately")
    if problems:
        raise qbxml.QBError("-", "\n".join(problems))
    record["corrected"] = []
    for i, inv, line_id, new in fixes:
        req = qbxml.invoice_amount_mod(inv, line_id, new)
        rs = qbxml.parse_response(qb.send(qbxml.envelope(req)))[0]
        done = "".join(f" ({x} was already corrected.)" for x in record["corrected"])
        if not rs.ok:
            raise qbxml.QBError(rs.code, f"Invoice '{i['ref']}' could not be corrected: {rs.message}; "
                                         f"payment not entered.{done}", req)
        now = qbxml.read_invoices(rs)
        if not now or Decimal(now[0]["subtotal"] or "0") != i["amount"] or Decimal(now[0]["balance"] or "0") != i["amount"]:
            raise qbxml.QBError("-", f"Invoice '{i['ref']}' was changed but does not show {i['amount']:,.2f}; payment "
                                     f"not entered. Check the invoice in QuickBooks.{done}", req)
        record["corrected"].append(f"invoice {i['ref']} from {i['invoice_amount']:,.2f} to {i['amount']:,.2f}")
    record["ar_account"] = ar.pop()
    return record


def confirm_bill_item(rs, record):
    """After the change: QuickBooks must return the same bill amount and paid status."""
    new = qbxml.read_bill_lines(rs)
    if new and (Decimal(new["amount_due"] or "0") != record["amount"] or new["is_paid"] != record["was_paid"]):
        raise qbxml.QBError("-", f"Item was changed, but the bill is now {new['amount_due']} "
                                 f"({'paid' if new['is_paid'] else 'unpaid'}); check it in QuickBooks")


def post(qb, record, company="", source="Screen"):
    """Send one checked record to QuickBooks. Returns the new TxnID/ListID.
    Raises QBError (rejected by QuickBooks) or QBConnectError (connection problem).
    Every attempt is written to the posting log."""
    name, party, amount = describe(record)
    date = show_date(record.get("date", ""))
    label = KINDS[record["kind"]]
    req = ""
    answer = ""
    try:
        if record["kind"] == "paybill":
            resolve_bills(qb, record)
            if any(b.get("discount") or b.get("bill_amount") is not None for b in record["bills"]):
                check_bill_amounts(qb, record)
        elif record["kind"] == "paybill_bank":
            check_paybill_bank(qb, record)
        elif record["kind"] == "bill_delete":
            check_bill_delete(qb, record)
        elif record["kind"] == "bill_item":
            check_bill_item(qb, record)
        elif record["kind"] == "receive_payment":
            check_receive_payment(qb, record)
        req = qbxml.envelope(qbxml.build(record))
        answer = qb.send(req)
        rs = qbxml.parse_response(answer)[0]
        if not rs.ok:
            raise qbxml.QBError(rs.code, rs.message + (
                f" (payment not entered, but QuickBooks was already changed: {', '.join(record['corrected'])})"
                if record.get("corrected") else ""), req, answer)
        if record["kind"] == "bill_item":
            confirm_bill_item(rs, record)
        new_id = qbxml.added_id(rs)
        storage.log(company, label, name, party, date, amount,
                    {"bill_delete": "Deleted", "bill_item": "Changed"}.get(record["kind"], "Added"), new_id,
                    "; ".join((["Corrected " + ", ".join(record["corrected"])] if record.get("corrected") else [])
                              + ([rs.message] if rs.severity == "Warn" else [])), source)
        return new_id
    except qbxml.QBError as e:
        path = storage.save_error(record["kind"], req, answer, e.message)
        storage.log(company, label, name, party, date, amount, "Rejected", "",
                    f"{e.message}" + (f" (details: {path})" if path else ""), source)
        raise
    except Exception as e:
        storage.log(company, label, name, party, date, amount, "Failed", "", str(e), source)
        raise
