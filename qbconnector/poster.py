"""Load lists from QuickBooks and post checked records, with logging."""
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
        req = qbxml.envelope(qbxml.build(record))
        answer = qb.send(req)
        rs = qbxml.parse_response(answer)[0]
        if not rs.ok:
            raise qbxml.QBError(rs.code, rs.message, req, answer)
        if record["kind"] == "bill_item":
            confirm_bill_item(rs, record)
        new_id = qbxml.added_id(rs)
        storage.log(company, label, name, party, date, amount,
                    {"bill_delete": "Deleted", "bill_item": "Changed"}.get(record["kind"], "Added"), new_id,
                    rs.message if rs.severity == "Warn" else "", source)
        return new_id
    except qbxml.QBError as e:
        path = storage.save_error(record["kind"], req, answer, e.message)
        storage.log(company, label, name, party, date, amount, "Rejected", "",
                    f"{e.message}" + (f" (details: {path})" if path else ""), source)
        raise
    except Exception as e:
        storage.log(company, label, name, party, date, amount, "Failed", "", str(e), source)
        raise
