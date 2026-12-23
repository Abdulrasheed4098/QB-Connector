"""Checks every request the app can build against Intuit's qbXML 13.0 schema.

The schema files come with the QuickBooks SDK (or github.com/johnballantyne/qbxml lib/xsd).
Set QBXML_XSD_DIR to the folder holding qbxmlops130.xsd; the schema test is skipped otherwise.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from qbconnector import qbxml  # noqa: E402
from qbconnector.records import check, Lists  # noqa: E402

SAMPLES = {
    "item": [
        dict(type="Inventory", name="7Up 1.5ltr", parent="Beverages", sales_desc="7Up bottle",
             price="150", income_account="Sales", purchase_desc="7Up bottle", cost="110",
             expense_account="Cost of Goods Sold", asset_account="Inventory Asset",
             pref_vendor="Pepsi Co", reorder_point="10", qty_on_hand="24", total_value="2640",
             as_of="01/11/2026"),
        dict(type="Non-inventory", name="A4 Paper Rim", income_account="Stationery Expense"),
        dict(type="Non-inventory", name="Fry Oil 16L", price="0", income_account="Sales",
             cost="7500", expense_account="Kitchen Supplies", pref_vendor="Pepsi Co"),
        dict(type="Service", name="Pest Control", sales_desc="Monthly", price="5000",
             income_account="Repairs & Maintenance", inactive="yes"),
        dict(type="Other Charge", name="Delivery Charge", price="200", income_account="Sales"),
    ],
    "vendor": [dict(name="Pepsi Co", company="Pepsi Pakistan", addr1="Plot 1", addr2="Gulberg",
                    city="Lahore", phone="042-111", email="a@b.com", contact="Ali",
                    print_as="Pepsi Pakistan Pvt Ltd", account_no="C-123", ntn="1234567-8",
                    terms="Net 30", open_balance="1,000", open_balance_date="01/07/2026",
                    notes="Main supplier")],
    "customer": [dict(name="Askari Bank", company="Askari Bank Ltd", addr1="HO", city="Rawalpindi",
                      phone="051", email="x@y.com", contact="Bilal", terms="Net 30",
                      account_no="9", open_balance="500", open_balance_date="01/07/2026", notes="n"),
                 dict(name="Askari Bank:Discount Nov", parent=None)],
    "account": [dict(name="MCB Gulberg", type="Bank", number="1010", desc="Main", bank_no="0123456",
                     open_balance="10000", open_balance_date="30/06/2026"),
                dict(name="Expenses:Gas Bill", type="Expense")],
    "invoice": [dict(customer="MCB Bank", date="31/10/2026", ref="DC-OCT-01", cls="Store 1",
                     po="Oct claim", terms="Net 30", due_date="30/11/2026", memo="Oct discount share",
                     lines=[dict(item="Bank Discount Receivable", desc="Oct 2026 MCB share", amount="45,250.50"),
                            dict(item="Bank Discount Receivable", qty="2", rate="100", cls="Store 2")])],
    "bill": [dict(vendor="Pepsi Co", date="05/11/2026", due_date="05/12/2026", ref="INV-1001",
                  terms="Net 30", memo="Nov drinks",
                  lines=[dict(kind="Item", target="7Up 1.5ltr", qty="24", rate="110", cls="Store 1"),
                         dict(kind="Expense", target="Freight", amount="500", desc="cartage",
                              cls="Store 1", customer="Askari Bank"),
                         dict(kind="Item", target="Delivery Charge", amount="200")])],
    "cheque": [dict(bank="MCB Gulberg", payee="Pepsi Co", date="05/11/2026", ref="123456",
                    memo="Daily Cash Expenses Payment",
                    lines=[dict(kind="Expense", target="Petty Cash", amount="25,000", cls="Store 1"),
                           dict(kind="Item", target="A4 Paper Rim", qty="2", rate="1200")]),
               dict(bank="MCB Gulberg", date="05/11/2026", to_print="yes",
                    lines=[dict(target="Petty Cash", amount="100")])],
    "journal": [dict(date="05/11/2026", ref="JV-11", adjusting="yes",
                     lines=[dict(account="Bank Charges", debit="150", memo="SMS", cls="Store 1"),
                            dict(account="Accounts Payable", credit="100", name="Pepsi Co"),
                            dict(account="MCB Gulberg", credit="50")])],
    "deposit": [dict(account="MCB Gulberg", date="05/11/2026", memo="Card settlement",
                     lines=[dict(from_name="Askari Bank", from_account="Bank Discount Receivable",
                                 memo="Oct", cheque_no="998", cls="Store 1", amount="12,345.67"),
                            dict(from_account="Sales", amount="100")])],
    "transfer": [dict(date="05/11/2026", from_account="MCB Gulberg", to_account="Petty Cash",
                      amount="5000", memo="cash", cls="Store 1")],
    "paybill": [dict(vendor="Pepsi Co", date="05/11/2026", bank="MCB Gulberg", ref="654321",
                     memo="Oct bills", bills=[dict(txn_id="1A2B-123", amount="1000"),
                                              dict(txn_id="1A2C-124", amount="250.5")]),
                dict(vendor="Pepsi Co", date="05/11/2026", bank="MCB Gulberg", memo="cash, no cheque no",
                     bills=[dict(txn_id="1A2B-123", amount="10")]),
                dict(vendor="Pepsi Co", date="05/11/2026", bank="MCB Gulberg", to_print="y",
                     bills=[dict(txn_id="1A2B-123", amount="10")]),
                dict(vendor="Pepsi Co", date="23/10/2026", bank="MCB Gulberg", ref="4587", memo="WHT",
                     bills=[dict(txn_id="1A2B-123", bill_ref="268393", bill_amount="3800", amount="3790",
                                 discount="10", discount_account="Withholding Tax Payable")])],
}


def all_requests():
    out = []
    for kind, raws in SAMPLES.items():
        for raw in raws:
            r = check(kind, raw, None)
            out.append((kind, qbxml.build(r)))
    mv = check("paybill_bank", dict(txn_id="41F074-1794352803", from_bank="MCB Gulberg",
                                    to_bank="UBL Bahria Town 4007", amount="12000"), None)
    mv["edit_seq"] = "1794352803"
    out.append(("paybill_bank", qbxml.build(mv)))
    out.append(("bill_delete", qbxml.build(check("bill_delete", dict(txn_id="4286F7-1797642938", vendor="Sigma",
                                                                     ref="4971", amount="20364"), None))))
    out.append(("query", qbxml.bill_for_delete_query("4286F7-1797642938")))
    out.append(("query", qbxml.billpay_by_id_query("41F074-1794352803")))
    out.append(("query", qbxml.open_bills_query("Pepsi Co")))
    out.append(("query", qbxml.bills_by_id_query(["1A2B-123", "1A2C-124"])))
    from qbconnector.agent import PRESETS
    for name, q in PRESETS.items():
        out.append((name, q))
    for q in qbxml.lists_query():
        out.append(("query", q))
    return out


def test_schema():
    xsd_dir = os.environ.get("QBXML_XSD_DIR")
    if not xsd_dir:
        print("schema test skipped (QBXML_XSD_DIR not set)")
        return
    from lxml import etree
    schema = etree.XMLSchema(etree.parse(os.path.join(xsd_dir, "qbxmlops130.xsd")))
    bad = 0
    for kind, req in all_requests():
        doc = etree.fromstring(qbxml.envelope(req).split("?>", 2)[2].encode())
        if not schema.validate(doc):
            bad += 1
            print(f"INVALID {kind}: {schema.error_log}\n  {req}\n")
    whole = qbxml.envelope(*[r for _, r in all_requests()])
    assert schema.validate(etree.fromstring(whole.split("?>", 2)[2].encode())), schema.error_log
    assert bad == 0, f"{bad} invalid requests"
    print(f"schema: {len(all_requests())} requests valid")


def test_lists_and_checks():
    resp = """<?xml version="1.0" ?><QBXML><QBXMLMsgsRs>
    <HostQueryRs statusCode="0" statusSeverity="Info" statusMessage="Status OK"><HostRet><ProductName>QB</ProductName></HostRet></HostQueryRs>
    <CompanyQueryRs statusCode="0"><CompanyRet><CompanyName>Arcadian Cafe</CompanyName></CompanyRet></CompanyQueryRs>
    <AccountQueryRs statusCode="0"><AccountRet><FullName>MCB Gulberg</FullName><AccountType>Bank</AccountType></AccountRet>
      <AccountRet><FullName>Sales</FullName><AccountType>Income</AccountType></AccountRet>
      <AccountRet><FullName>Accounts Payable</FullName><AccountType>AccountsPayable</AccountType></AccountRet>
      <AccountRet><FullName>Expenses</FullName><AccountType>Expense</AccountType></AccountRet>
      <AccountRet><FullName>Bank Charges</FullName><AccountType>Expense</AccountType></AccountRet></AccountQueryRs>
    <VendorQueryRs statusCode="0"><VendorRet><Name>Pepsi Co</Name></VendorRet></VendorQueryRs>
    <CustomerQueryRs statusCode="1" statusSeverity="Info" statusMessage="no match"/>
    <ItemQueryRs statusCode="0"><ItemServiceRet><FullName>Pest Control</FullName></ItemServiceRet>
      <ItemInventoryRet><FullName>Bev:7Up</FullName></ItemInventoryRet></ItemQueryRs>
    <ClassQueryRs statusCode="0"><ClassRet><FullName>Store 1</FullName></ClassRet></ClassQueryRs>
    </QBXMLMsgsRs></QBXML>"""
    rs = qbxml.parse_response(resp)
    assert all(r.ok for r in rs)
    L = qbxml.fill_lists(Lists(), rs)
    assert L.company == "Arcadian Cafe" and L.items["Bev:7Up"] == "Inventory Part"
    # exact spelling restored
    r = check("journal", dict(date="1/1/2026", lines=[
        dict(account="bank charges", debit="10", cls="store 1"),
        dict(account="mcb gulberg", credit="10")]), L)
    assert r["lines"][0]["account"] == "Bank Charges" and r["lines"][0]["cls"] == "Store 1"
    # problems reported together
    for kind, raw, expect in [
        ("journal", dict(date="1/1/2026", lines=[dict(account="Bank Charges", debit="10"),
                                                 dict(account="MCB Gulberg", credit="9")]), "not equal"),
        ("journal", dict(date="1/1/2026", lines=[dict(account="Accounts Payable", debit="10"),
                                                 dict(account="MCB Gulberg", credit="10")]), "Name (vendor"),
        ("bill", dict(vendor="Nobody", date="31/02/2026", lines=[]), "not found"),
        ("bill", dict(vendor="Pepsi Co", date="5/11/2026",
                      lines=[dict(kind="Item", target="Pest Control", qty="2", rate="10", amount="25")]),
         "Qty x Rate"),
        ("item", dict(type="Service", name="Pest Control", income_account="Sales"), "already exists"),
        ("item", dict(type="Gadget", name="X"), "not valid"),
        ("item", dict(type="Inventory", name="Y", income_account="Sales"), "COGS Account is required"),
        ("account", dict(name="Expenses:Gas", type="Bank"), "same type"),
        ("cheque", dict(bank="Sales", date="1/1/2026", lines=[dict(target="Sales", amount="1")]),
         "not a Bank"),
        ("vendor", dict(name="x" * 50), "too long"),
    ]:
        try:
            check(kind, raw, L)
        except ValueError as e:
            assert expect in str(e), (kind, expect, str(e))
        else:
            raise AssertionError(f"{kind}: expected error '{expect}'")
    L.add_name("customers", "Askari Bank")
    inv = check("invoice", dict(customer="Askari Bank", date="31/10/2026", cls="Store 1",
                                lines=[dict(item="Pest Control", amount="1000")]), L)
    assert inv["lines"][0]["cls"] == "Store 1" and str(inv["total"]) == "1000.00"
    x = qbxml.build(inv)
    assert "<InvoiceLineAdd><ItemRef><FullName>Pest Control</FullName></ItemRef><ClassRef><FullName>Store 1" in x, x
    # sub-item via name with colon
    r = check("item", dict(type="Service", name="Bev:Tea", income_account="Sales"), None)
    assert r["name"] == "Tea" and r["parent"] == "Bev"
    print("lists & checks ok")


def test_errors_and_ids():
    resp = """<QBXML><QBXMLMsgsRs><BillAddRs requestID="1" statusCode="3140" statusSeverity="Error"
      statusMessage="There is an invalid reference to QuickBooks Vendor &quot;X&quot;"/></QBXMLMsgsRs></QBXML>"""
    rs = qbxml.parse_response(resp)[0]
    assert not rs.ok and rs.code == 3140 and '"X"' in rs.message
    ok = """<QBXML><QBXMLMsgsRs><BillAddRs statusCode="0" statusSeverity="Info" statusMessage="Status OK">
      <BillRet><TxnID>12-345</TxnID></BillRet></BillAddRs></QBXMLMsgsRs></QBXML>"""
    assert qbxml.added_id(qbxml.parse_response(ok)[0]) == "12-345"
    env = qbxml.envelope("<HostQueryRq/>", "<CompanyQueryRq></CompanyQueryRq>")
    assert '<HostQueryRq requestID="1"/>' in env and '<CompanyQueryRq requestID="2">' in env
    # escaping
    r = check("vendor", dict(name='A & B "Traders" <Pvt>'))
    assert "A &amp; B &quot;Traders&quot; &lt;Pvt&gt;" in qbxml.build(r)
    print("errors & ids ok")


def test_paybill_discount():
    from qbconnector import poster
    from qbconnector.demo import FakeQB
    from qbconnector.util import InputError
    raw = dict(vendor="Pepsi Co", date="23/10/2026", bank="MCB Gulberg", ref="4587",
               bills=[dict(txn_id="B-1", bill_ref="INV-9", bill_amount="1000", amount="997.50",
                           discount="2.50", discount_account="Withholding Tax Payable")])
    r = check("paybill", raw)
    assert str(r["total"]) == "997.50" and str(r["discount_total"]) == "2.50"
    x = qbxml.build(r)
    assert ("<TxnID>B-1</TxnID><PaymentAmount>997.50</PaymentAmount><DiscountAmount>2.50</DiscountAmount>"
            "<DiscountAccountRef><FullName>Withholding Tax Payable</FullName></DiscountAccountRef>") in x, x
    # no discount -> no discount elements
    assert "Discount" not in qbxml.build(check("paybill", dict(raw, bills=[dict(txn_id="B-1", amount="5")])))
    # discount needs an account
    try:
        check("paybill", dict(raw, bills=[dict(txn_id="B-1", amount="997.50", discount="2.50")]))
        raise AssertionError("discount without account accepted")
    except InputError as e:
        assert "Discount Account is required" in str(e)
    # payment + discount must equal the voucher's bill amount
    try:
        check("paybill", dict(raw, bills=[dict(txn_id="B-1", bill_amount="1000", amount="990",
                                               discount="2.50", discount_account="WHT")]))
        raise AssertionError("mismatch accepted")
    except InputError as e:
        assert "does not equal the bill amount" in str(e)
    # QuickBooks bill amount checked against the voucher before posting
    qb = FakeQB()
    poster.post(qb, check("paybill", raw), "Test")
    assert any("BillPaymentCheckAdd" in s and "<DiscountAmount>2.50" in s for s in qb.sent)
    qb = FakeQB()
    bad = dict(raw, bills=[dict(txn_id="B-1", bill_amount="1300", amount="1297.50", discount="2.50",
                                discount_account="Withholding Tax Payable")])
    try:
        poster.post(qb, check("paybill", bad), "Test")
        raise AssertionError("amount difference not caught")
    except qbxml.QBError as e:
        assert "Amount differs" in e.message and "1,000.00 in QuickBooks" in e.message and "1,300.00" in e.message
    assert not any("BillPaymentCheckAdd" in s for s in qb.sent)
    print("paybill discount ok")




def test_paybill_bank():
    """Move a bill payment to another bank: checked against QuickBooks first."""
    from decimal import Decimal
    from qbconnector import poster

    class FakeQB:
        def __init__(self, bank, amount):
            self.bank, self.amount, self.sent = bank, amount, []

        def send(self, xml):
            self.sent.append(xml)
            if "BillPaymentCheckQueryRq" in xml:
                return ('<?xml version="1.0" ?><QBXML><QBXMLMsgsRs><BillPaymentCheckQueryRs statusCode="0" '
                        'statusSeverity="Info" statusMessage="Status OK"><BillPaymentCheckRet><TxnID>T-1</TxnID>'
                        '<EditSequence>777</EditSequence><PayeeEntityRef><FullName>Pepsi Co</FullName>'
                        f'</PayeeEntityRef><TxnDate>2026-11-05</TxnDate><BankAccountRef><FullName>{self.bank}'
                        f'</FullName></BankAccountRef><Amount>{self.amount}</Amount></BillPaymentCheckRet>'
                        '</BillPaymentCheckQueryRs></QBXMLMsgsRs></QBXML>')
            return ('<?xml version="1.0" ?><QBXML><QBXMLMsgsRs><BillPaymentCheckModRs statusCode="0" '
                    'statusSeverity="Info" statusMessage="Status OK"><BillPaymentCheckRet><TxnID>T-1</TxnID>'
                    '</BillPaymentCheckRet></BillPaymentCheckModRs></QBXMLMsgsRs></QBXML>')

    rec = lambda: check("paybill_bank", dict(txn_id="T-1", from_bank="UBL Liberty Market Branch",
                                             to_bank="UBL Bahria Town 4007", amount="12,000"), None)
    r = rec()
    assert r["amount"] == Decimal("12000")
    poster.check_paybill_bank(FakeQB("UBL Liberty Market Branch", "12000.00"), r)
    assert r["edit_seq"] == "777" and r["vendor"] == "Pepsi Co"
    x = qbxml.build(r)
    assert "<EditSequence>777</EditSequence>" in x and "UBL Bahria Town 4007" in x and "AppliedToTxnMod" not in x
    for bank, amount, msg in [("MCB Gulberg", "12000.00", "not 'UBL Liberty"),
                              ("UBL Bahria Town 4007", "12000.00", "Already in"),
                              ("UBL Liberty Market Branch", "11000.00", "not 12,000.00")]:
        try:
            poster.check_paybill_bank(FakeQB(bank, amount), rec())
            raise AssertionError("should have been rejected")
        except qbxml.QBError as e:
            assert msg in e.message, e.message
    try:
        check("paybill_bank", dict(txn_id="", from_bank="A", to_bank="A"), None)
        raise AssertionError("should fail")
    except Exception as e:
        assert "TxnID" in str(e) and "same" in str(e)
    print("paybill_bank ok")


def test_bill_delete():
    """Delete an unpaid bill: vendor, ref and amount checked; refused if anything is applied."""
    from qbconnector import poster

    class FakeQB:
        def __init__(self, vendor="Sheikh Store", ref="2008", due="54199.00", open_="54199.00",
                     paid="false", linked=""):
            self.v, self.ref, self.due, self.open, self.paid, self.linked, self.sent = \
                vendor, ref, due, open_, paid, linked, []

        def send(self, xml):
            self.sent.append(xml)
            if "BillQueryRq" in xml:
                return ('<?xml version="1.0" ?><QBXML><QBXMLMsgsRs><BillQueryRs statusCode="0" '
                        'statusSeverity="Info" statusMessage="Status OK"><BillRet><TxnID>B-9</TxnID>'
                        f'<VendorRef><FullName>{self.v}</FullName></VendorRef><TxnDate>2026-11-24</TxnDate>'
                        f'<RefNumber>{self.ref}</RefNumber><AmountDue>{self.due}</AmountDue>'
                        f'<OpenAmount>{self.open}</OpenAmount><IsPaid>{self.paid}</IsPaid>{self.linked}'
                        '</BillRet></BillQueryRs></QBXMLMsgsRs></QBXML>')
            return ('<?xml version="1.0" ?><QBXML><QBXMLMsgsRs><TxnDelRs statusCode="0" statusSeverity="Info" '
                    'statusMessage="Status OK"><TxnDelType>Bill</TxnDelType><TxnID>B-9</TxnID>'
                    '<TimeDeleted>2026-12-19T07:00:00</TimeDeleted></TxnDelRs></QBXMLMsgsRs></QBXML>')

    rec = lambda: check("bill_delete", dict(txn_id="B-9", vendor="Sheikh Store", ref="2008", amount="54,199"), None)
    qb = FakeQB()
    assert poster.post(qb, rec(), "Test") == "B-9"
    assert "<TxnDelType>Bill</TxnDelType><TxnID>B-9</TxnID>" in qb.sent[-1]
    assert "<IncludeLinkedTxns>true</IncludeLinkedTxns>" in qb.sent[0]
    qb = FakeQB(open_="91231.00")   # QB 2015: vendor balance reported as OpenAmount, bill still unpaid
    assert poster.post(qb, rec(), "Test") == "B-9"
    pay = "<LinkedTxn><TxnID>P-1</TxnID><TxnType>BillPaymentCheck</TxnType><RefNumber>2100914</RefNumber></LinkedTxn>"
    for fake, msg in [(FakeQB(vendor="Gulf Butchery"), "not 'Sheikh Store'"), (FakeQB(ref="2009"), "not '2008'"),
                      (FakeQB(due="54000.00", open_="54000.00"), "not 54,199.00"),
                      (FakeQB(linked=pay, open_="0.00"), "BillPaymentCheck 2100914"),
                      (FakeQB(paid="true", open_="0.00"), "payment or credit applied")]:
        try:
            poster.post(fake, rec(), "Test")
            raise AssertionError("should have been refused: " + msg)
        except qbxml.QBError as e:
            assert msg in e.message, e.message
        assert not any("TxnDelRq" in s for s in fake.sent)
    try:
        check("bill_delete", dict(txn_id="", vendor="", amount=""), None)
        raise AssertionError("should fail")
    except Exception as e:
        assert "TxnID" in str(e) and "Vendor" in str(e) and "amount" in str(e).lower()
    print("bill_delete ok")



def test_bill_item():
    """Change the item on a paid bill; other lines kept, amount and payment untouched."""
    from qbconnector import poster

    class FakeQB:
        def __init__(self, item="Dalda", due="186000.00", after="186000.00"):
            self.item, self.due, self.after, self.sent = item, due, after, []

        def send(self, xml):
            self.sent.append(xml)
            tag, due = ("BillModRs", self.after) if "BillModRq" in xml else ("BillQueryRs", self.due)
            return (f'<?xml version="1.0" ?><QBXML><QBXMLMsgsRs><{tag} statusCode="0" statusSeverity="Info" '
                    'statusMessage="Status OK"><BillRet><TxnID>B-9</TxnID><EditSequence>77</EditSequence>'
                    '<VendorRef><FullName>Alba Traders</FullName></VendorRef><RefNumber>6964</RefNumber>'
                    f'<AmountDue>{due}</AmountDue><IsPaid>true</IsPaid>'
                    f'<ItemLineRet><TxnLineID>L-1</TxnLineID><ItemRef><FullName>{self.item}</FullName></ItemRef>'
                    '<Desc>Oil &amp; tin</Desc><Quantity>20</Quantity><Cost>9200.00</Cost><Amount>184000.00</Amount>'
                    '<ClassRef><FullName>Store 1</FullName></ClassRef></ItemLineRet>'
                    '<ItemLineRet><TxnLineID>L-2</TxnLineID><ItemRef><FullName>Sugar</FullName></ItemRef>'
                    f'<Amount>2000.00</Amount></ItemLineRet></BillRet></{tag}></QBXMLMsgsRs></QBXML>')

    rec = lambda **k: check("bill_item", dict(dict(txn_id="B-9", vendor="Alba Traders", ref="6964", amount="186,000",
                                                   from_item="Dalda", to_item="Fry All"), **k), None)
    qb = FakeQB()
    assert poster.post(qb, rec(), "Test") == "B-9"
    assert ("<BillMod><TxnID>B-9</TxnID><EditSequence>77</EditSequence><ItemLineMod><TxnLineID>L-1</TxnLineID>"
            "<ItemRef><FullName>Fry All</FullName></ItemRef><Desc>Oil &amp; tin</Desc><Quantity>20</Quantity>"
            "<Amount>184000.00</Amount><ClassRef><FullName>Store 1</FullName></ClassRef></ItemLineMod>"
            "<ItemLineMod><TxnLineID>L-2</TxnLineID></ItemLineMod></BillMod>") in qb.sent[-1], qb.sent[-1]
    for fake, r, msg in [(FakeQB(), rec(vendor="X"), "not 'X'"), (FakeQB(), rec(ref="1"), "not '1'"),
                         (FakeQB(due="1.00"), rec(), "not 186,000.00"), (FakeQB(item="Ghee"), rec(), "No line with"),
                         (FakeQB(after="1.00"), rec(), "is now 1.00")]:
        try:
            poster.post(fake, r, "Test")
            raise AssertionError("should have been refused: " + msg)
        except qbxml.QBError as e:
            assert msg in e.message, e.message
        assert msg == "is now 1.00" or not any("BillModRq" in s for s in fake.sent)
    print("bill_item ok")



def test_receive_payment():
    """Customer payment applied to the right open invoice; wrong or paid invoices are refused."""
    from qbconnector import poster

    class FakeQB:
        def __init__(self, bal="1081336.00", cust="United Bank Limited", n=1):
            self.bal, self.cust, self.n, self.sent = bal, cust, n, []

        def send(self, xml):
            self.sent.append(xml)
            head = '<?xml version="1.0" ?><QBXML><QBXMLMsgsRs>'
            ok = 'statusCode="0" statusSeverity="Info" statusMessage="Status OK"'
            if "ReceivePaymentAddRq" in xml:
                return (head + f'<ReceivePaymentAddRs {ok}><ReceivePaymentRet><TxnID>RP-1</TxnID></ReceivePaymentRet>'
                        '</ReceivePaymentAddRs></QBXMLMsgsRs></QBXML>')
            inv = (f'<InvoiceRet><TxnID>I-1</TxnID><CustomerRef><FullName>{self.cust}</FullName></CustomerRef>'
                   '<ARAccountRef><FullName>Accounts Receivable</FullName></ARAccountRef><RefNumber>2026-11-10</RefNumber>'
                   f'<BalanceRemaining>{self.bal}</BalanceRemaining></InvoiceRet>')
            return head + f'<InvoiceQueryRs {ok}>' + inv * self.n + '</InvoiceQueryRs></QBXMLMsgsRs></QBXML>'

    rec = lambda: check("receive_payment", dict(customer="United Bank Limited", date="22/12/2026",
                                                account="Standard Chartered", memo="Nov & Dec",
                                                invoices=[dict(ref="2026-11-10", amount="1,081,336")]), None)
    qb = FakeQB()
    assert poster.post(qb, rec(), "Test") == "RP-1"
    assert ("<ReceivePaymentAdd><CustomerRef><FullName>United Bank Limited</FullName></CustomerRef>"
            "<ARAccountRef><FullName>Accounts Receivable</FullName></ARAccountRef><TxnDate>2026-12-22</TxnDate>"
            "<TotalAmount>1081336.00</TotalAmount><Memo>Nov &amp; Dec</Memo>"
            "<DepositToAccountRef><FullName>Standard Chartered</FullName></DepositToAccountRef>"
            "<AppliedToTxnAdd><TxnID>I-1</TxnID><PaymentAmount>1081336.00</PaymentAmount></AppliedToTxnAdd>"
            "</ReceivePaymentAdd>") in qb.sent[-1], qb.sent[-1]
    for fake, msg in [(FakeQB(bal="0.00"), "has 0.00 open"), (FakeQB(cust="MCB"), "not found"), (FakeQB(n=2), "2 invoices")]:
        try:
            poster.post(fake, rec(), "Test")
            raise AssertionError("should have been refused: " + msg)
        except qbxml.QBError as e:
            assert msg in e.message, e.message
        assert len(fake.sent) == 1

    # bank paid less than the invoice: the invoice is corrected first, then received in full
    class FixQB:
        def __init__(self, total="1081336.00", bal=None, lines=((("L1"), "Bank Discount Receivable", "1081336.00"),),
                     applied="0", pay_ok=True, mod_total=None):
            self.total, self.bal, self.lines, self.applied = total, bal or total, lines, applied
            self.pay_ok, self.mod_total, self.sent = pay_ok, mod_total, []

        def send(self, xml):
            self.sent.append(xml)
            ok = 'statusCode="0" statusSeverity="Info" statusMessage="Status OK"'
            if "ReceivePaymentAddRq" in xml:
                rs = (f'<ReceivePaymentAddRs {ok}><ReceivePaymentRet><TxnID>RP-2</TxnID></ReceivePaymentRet></ReceivePaymentAddRs>'
                      if self.pay_ok else '<ReceivePaymentAddRs statusCode="3180" statusSeverity="Error" statusMessage="locked"/>')
            else:
                tag = "InvoiceModRs" if "InvoiceModRq" in xml else "InvoiceQueryRs"
                if tag == "InvoiceModRs":
                    self.total = self.bal = self.mod_total or "1080000.00"
                rs = (f'<{tag} {ok}><InvoiceRet><TxnID>I-1</TxnID><EditSequence>77</EditSequence><CustomerRef><FullName>United '
                      'Bank Limited</FullName></CustomerRef><ARAccountRef><FullName>AR</FullName></ARAccountRef><RefNumber>'
                      f'2026-11-10</RefNumber><Subtotal>{self.total}</Subtotal><SalesTaxTotal>0.00</SalesTaxTotal><AppliedAmount>'
                      f'{self.applied}</AppliedAmount><BalanceRemaining>{self.bal}</BalanceRemaining>'
                      + "".join(f"<InvoiceLineRet><TxnLineID>{i}</TxnLineID><ItemRef><FullName>{n}</FullName></ItemRef><Quantity>1"
                                f"</Quantity><Amount>{a}</Amount></InvoiceLineRet>" for i, n, a in self.lines)
                      + f'</InvoiceRet></{tag}>')
            return '<?xml version="1.0" ?><QBXML><QBXMLMsgsRs>' + rs + '</QBXMLMsgsRs></QBXML>'

    def fix(**k):
        return check("receive_payment", dict(customer="United Bank Limited", date="22/12/2026", account="Standard Chartered",
                                             invoices=[dict(ref="2026-11-10", amount="1080000", invoice_amount="1081336", **k)]), None)
    qb, r = FixQB(), fix()
    assert poster.post(qb, r, "Test") == "RP-2" and len(qb.sent) == 3
    assert ("<InvoiceMod><TxnID>I-1</TxnID><EditSequence>77</EditSequence><InvoiceLineMod><TxnLineID>L1</TxnLineID>"
            "<Quantity>1</Quantity><Amount>1080000.00</Amount></InvoiceLineMod></InvoiceMod>") in qb.sent[1], qb.sent[1]
    assert "<TotalAmount>1080000.00</TotalAmount>" in qb.sent[2] and r["corrected"]
    qb = FixQB(total="1080000.00")          # sent again after the correction: only the payment
    assert poster.post(qb, fix(), "Test") == "RP-2" and len(qb.sent) == 2
    two = (("L1", "A", "1000000.00"), ("L2", "B", "81336.00"))
    qb = FixQB(lines=two)
    poster.post(qb, fix(item="b"), "Test")
    assert "<TxnLineID>L1</TxnLineID></InvoiceLineMod>" in qb.sent[1] and "<Amount>80000.00</Amount>" in qb.sent[1]
    for fake, k, msg, sent in [(FixQB(lines=two), {}, "2 matching lines", 1), (FixQB(total="999.00"), {}, "is 999.00 in QuickBooks", 1),
                               (FixQB(bal="500.00", applied="-1080836.00"), {}, "already has a payment", 1),
                               (FixQB(mod_total="5.00"), {}, "does not show", 2), (FixQB(pay_ok=False), {}, "already changed", 3)]:
        try:
            poster.post(fake, fix(**k), "Test")
            raise AssertionError("should have been refused: " + msg)
        except qbxml.QBError as e:
            assert msg in e.message, e.message
        assert len(fake.sent) == sent, (msg, len(fake.sent))
    print("receive_payment ok")


def test_companies():
    """Company files are learned at connect; an unknown or double company is never guessed."""
    from qbconnector import storage
    s = {"company_files": [{"label": "Arc", "path": "/q/arc.qbw"}]}
    assert storage.remember_company(s, "Arcadian Cafe", "/q/arc.qbw") and len(s["company_files"]) == 1
    assert not storage.remember_company(s, "Arcadian Cafe", "/q/arc.qbw")
    assert storage.remember_company(s, "AVERTICAL", "/q/av.qbw")
    assert storage.company_index(s, "avertical ") == 1 and storage.company_index(s, "Other") == -1
    storage.remember_company(s, "AVERTICAL", "/q/copy.qbw")
    assert storage.company_index(s, "AVERTICAL") == -1
    print("companies ok")


def test_one_trip():
    """Item, bills and payments in one request; double bills refused; new bills read back."""
    import re
    from qbconnector import agent, poster, storage
    from qbconnector.records import Lists
    storage.log = lambda *a, **k: None
    storage.save_error = lambda *a, **k: ""

    class QB:
        def __init__(self, old=()):
            self.bills = {b["id"]: dict(b) for b in old}
            self.pays, self.n = [], 0

        def send(self, xml):
            ok = 'requestID="1" statusCode="0" statusSeverity="Info" statusMessage="ok"'
            g = lambda tag, s=xml: (re.findall(f"<{tag}>(.*?)</{tag}>", s, re.S) or [""])[0]
            if "<BillQueryRq" in xml:
                rows = list(self.bills.values())
                ids = re.findall("<TxnID>(.*?)</TxnID>", xml)
                if ids:
                    rows = [self.bills[i] for i in ids if i in self.bills]
                elif "<EntityFilter>" in xml:
                    rows = [b for b in rows if b["v"] in re.findall("<FullName>(.*?)</FullName>", xml)
                            and g("FromTxnDate") <= b["d"] <= g("ToTxnDate")]
                elif "NotPaidOnly" in xml:
                    rows = [b for b in rows if not b.get("paid")]
                line = lambda b: (f"<ItemLineRet><ClassRef><FullName>{b['c']}</FullName></ClassRef></ItemLineRet>"
                                  if "IncludeLineItems" in xml and b["c"] else "")
                body = "".join(f"<BillRet><TxnID>{b['id']}</TxnID><VendorRef><FullName>{b['v']}</FullName></VendorRef>"
                               f"<TxnDate>{b['d']}</TxnDate><RefNumber>{b['r']}</RefNumber><AmountDue>{b['a']}</AmountDue>"
                               f"<OpenAmount>{b['a']}</OpenAmount><IsPaid>{str(bool(b.get('paid'))).lower()}</IsPaid>"
                               f"{line(b)}</BillRet>" for b in rows)
                code = ok if rows else ok.replace('Code="0"', 'Code="1"')
                return f"<QBXML><QBXMLMsgsRs><BillQueryRs {code}>{body}</BillQueryRs></QBXMLMsgsRs></QBXML>"
            self.n += 1
            i = f"N-{self.n}"
            if "<BillAddRq" in xml:
                a = sum(float(x) for x in re.findall("<Amount>(.*?)</Amount>", xml))
                self.bills[i] = dict(id=i, v=g("FullName", g("VendorRef")), d=g("TxnDate"), r=g("RefNumber"), a=f"{a:.2f}",
                                     c=g("FullName", g("ClassRef")))
            if "<BillPaymentCheckAddRq" in xml:
                app = re.findall("<AppliedToTxnAdd>(.*?)</AppliedToTxnAdd>", xml, re.S)
                self.pays.append([re.findall("<TxnID>(.*?)</TxnID>", x)[0] for x in app])
            tag = re.search(r"<(\w+Add)Rq", xml).group(1)
            return (f"<QBXML><QBXMLMsgsRs><{tag}Rs {ok}><{tag[:-3]}Ret><TxnID>{i}</TxnID></{tag[:-3]}Ret></{tag}Rs>"
                    "</QBXMLMsgsRs></QBXML>")

    lists = Lists("Arcadian Cafe")
    lists.accounts = {"BOP": "Bank", "WHT": "OtherCurrentLiability", "Sales": "Income", "COGS": "CostOfGoodsSold",
                      "Inventory Asset": "OtherCurrentAsset"}
    lists.vendors, lists.items, lists.classes = ["Raza", "Noor"], {"Cream": "Inventory Part"}, ["Store 1", "Store 3"]
    lists.reindex()
    bill = lambda ref, a="1000", d="11/12/2026", v="Raza", c="Store 3", i="Cream", **k: dict(
        kind="bill", vendor=v, date=d, ref=ref, lines=[dict(kind="Item", target=i, qty="1", amount=a, cls=c)], **k)
    pay = lambda ref, a="1000", v="Raza", **k: dict(kind="paybill", vendor=v, date="12/12/2026", bank="BOP", ref="77",
                                                    bills=[dict(bill_ref=ref, amount=a, **k)])

    def run(qb, *records):
        req = agent.Request.__new__(agent.Request)
        req.data, req.error, req.title, req.company = {"records": list(records)}, None, "t", "Arcadian Cafe"
        bs = req.build(lists)
        assert all(b.status == "Ready" for b in bs), [b.error for b in bs]
        poster.post_all(qb, bs, "Arcadian Cafe", "t")
        return bs

    # new item + bill using it + WHT payment, all in one request
    item = dict(kind="item", type="Inventory", name="Quinoa", income_account="Sales", expense_account="COGS",
                asset_account="Inventory Asset")
    qb = QB()
    bs = run(qb, item, bill("1", i="Quinoa"), pay("1", "990", bill_amount="1000", discount="10", discount_account="WHT"))
    assert [b.status for b in bs] == ["Added"] * 3, [b.result for b in bs]
    assert qb.pays == [[bs[1].result]] and bs[1].verified["ok"] and "Quinoa" not in lists.items
    # one bill paid by two cheques
    qb = QB()
    bs = run(qb, bill("2"), pay("2", "400"), pay("2", "600"))
    assert qb.pays == [[bs[0].result]] * 2
    old = dict(id="O-1", v="Raza", d="2026-12-11", r="0055", a="1000.00", c="Store 3", paid=True)
    cases = [(bill("55"), True), (bill("55", a="900"), True), (bill("55", d="01/12/2026"), True),
             (bill("55", a="900", d="01/12/2026"), False), (bill("55", c="Store 1"), False),
             (bill("55", v="Noor"), False), (bill("56"), False), (bill("55", allow_duplicate=True), False)]
    for rec, refused in cases:
        qb = QB([old])
        bs = run(qb, rec, pay("55", v=rec["vendor"]) if refused else bill("99", v="Noor"))
        assert (bs[0].status == "Rejected") == refused, (rec, bs[0].status, bs[0].result)
        if refused:             # neither entered nor paid
            assert "Already in QuickBooks" in bs[0].result and bs[1].status == "Rejected" and not qb.pays
            assert len(qb.bills) == 1
    # without a number: vendor + date + amount + branch
    none = dict(old, r="")
    assert run(QB([none]), bill(""))[0].status == "Rejected" and run(QB([none]), bill("", a="5"))[0].status == "Added"
    # the same bill twice in one request; two branches with the same number
    assert [b.status for b in run(QB(), bill("7"), bill("7"))] == ["Added", "Rejected"]
    assert [b.status for b in run(QB(), bill("7"), bill("7", c="Store 1"))] == ["Added", "Added"]
    if os.environ.get("QBXML_XSD_DIR"):
        from lxml import etree
        schema = etree.XMLSchema(etree.parse(os.path.join(os.environ["QBXML_XSD_DIR"], "qbxmlops130.xsd")))
        for q in (qbxml.bills_of_vendors_query(["A & B", "C"], "2026-11-01", "2026-12-24"),
                  qbxml.bill_classes_query(["1-2", "3-4"])):
            assert schema.validate(etree.fromstring(qbxml.envelope(q).split("?>", 2)[2].encode())), schema.error_log
    print("one trip ok")


if __name__ == "__main__":
    test_one_trip()
    test_schema()
    test_lists_and_checks()
    test_errors_and_ids()
    test_paybill_discount()
    test_paybill_bank()
    test_bill_delete()
    test_bill_item()
    test_receive_payment()
    test_companies()
    print("ALL OK")
