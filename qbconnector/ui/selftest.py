"""--selftest: open the real window in demo mode, fill every screen, save, check the log.
Used by the build to prove the packaged app works. Writes selftest.txt."""
import os
import sys
import tempfile
import time


def run():
    os.environ["APPDATA"] = tempfile.mkdtemp()
    out = []
    ok = True

    def note(s):
        out.append(s)

    try:
        if sys.platform == "win32":
            import pythoncom  # noqa: F401
            import win32com.client  # noqa: F401
            note("pywin32 ok")
        import openpyxl
        note(f"openpyxl {openpyxl.__version__}")
        from .. import storage
        storage.FOLDER = os.environ["APPDATA"]
        storage.LOG_FILE = os.path.join(storage.FOLDER, "posting_log.csv")
        storage.ERROR_FOLDER = os.path.join(storage.FOLDER, "errors")
        storage.SETTINGS_FILE = os.path.join(storage.FOLDER, "settings.json")
        agent_dir = os.path.join(os.environ["APPDATA"], "agent")
        os.environ["QBC_AGENT_FOLDER"] = agent_dir
        from .app import App
        app = App(demo=True)
        msgs = []
        app.confirm = lambda t, m: True
        app.notify = lambda t, m: msgs.append(("info", t, m))
        app.error = lambda t, m: msgs.append(("error", t, m))
        app.update()

        def wait():
            t0 = time.time()
            while app.busy and time.time() - t0 < 20:
                app.update()
                time.sleep(0.02)
            app.update()

        app.connect()
        wait()
        assert app.lists and app.lists.company == "Arcadian Cafe", "lists not loaded"
        note(f"lists: {app.lists.summary()}")
        tabs = {type(t).__name__: t for t in app.tabs}

        # --- Agent Inbox: a request file arrives, is checked, posted, and a result is written
        import json
        assert os.path.exists(os.path.join(agent_dir, "lists - Arcadian Cafe.json")), "lists snapshot missing"
        req = {"request_id": "test-1", "title": "Oct bank discount", "company": "Arcadian Cafe",
               "records": [
                   {"kind": "invoice", "customer": "MCB Bank", "date": "31/10/2026", "ref": "ARC-1023",
                    "cls": "Store 1", "lines": [{"item": "Bank Discount Receivable", "amount": "45250.50"}]},
                   {"kind": "invoice", "customer": "Nobody Bank", "date": "31/10/2026",
                    "lines": [{"item": "Bank Discount Receivable", "amount": "1"}]},
                   {"kind": "teleport"}]}
        with open(os.path.join(agent_dir, "Inbox", "req1.json"), "w") as f:
            json.dump(req, f)
        ag = tabs["AgentTab"]
        ag.scan()
        assert ag.current and [b.status for b in ag.batches] == ["Ready", "Error", "Error"], \
            [(b.status, b.error) for b in ag.batches]
        ag.post()
        wait()
        res = json.load(open(os.path.join(agent_dir, "Results", "req1.result.json")))
        assert res["added"] == 1 and res["entries"][0]["status"] == "Added", res
        assert os.path.exists(os.path.join(agent_dir, "Done", "req1.json")) and not ag.requests
        sent = open(storage.LOG_FILE, encoding="utf-8-sig").read()
        assert "ARC-1023" in sent and "Agent" in sent
        note("agent inbox ok")
        # automatic posting: a correct request posts by itself, a wrong one waits with a .check.json
        ag.auto_var.set(True)
        ag._auto_changed()
        good = {"request_id": "auto-1", "title": "auto", "company": "Arcadian Cafe", "records": [
            {"kind": "invoice", "customer": "MCB Bank", "date": "03/11/2026", "ref": "2026-10-08",
             "cls": "Store 1", "lines": [{"item": "Bank Discount Receivable", "amount": "10"}]}]}
        bad = {"request_id": "auto-2", "title": "auto bad", "records": [{"kind": "invoice", "customer": "X"}]}
        for nm, d in (("auto1.json", good), ("auto2.json", bad)):
            with open(os.path.join(agent_dir, "Inbox", nm), "w") as f:
                json.dump(d, f)
        ag.scan(quiet=True)
        t0 = time.time()
        while time.time() - t0 < 30 and not (
                os.path.exists(os.path.join(agent_dir, "Results", "auto1.result.json"))
                and os.path.exists(os.path.join(agent_dir, "Results", "auto2.check.json"))):
            app.update()
            time.sleep(0.05)
        wait()
        r1 = json.load(open(os.path.join(agent_dir, "Results", "auto1.result.json")))
        assert r1["added"] == 1, r1
        assert os.path.exists(os.path.join(agent_dir, "Results", "auto2.check.json"))
        assert os.path.exists(os.path.join(agent_dir, "Inbox", "auto2.json"))
        ag.auto_var.set(False)
        ag._auto_changed()
        note("agent auto-post ok")
        # QuickBooks busy for a moment: nothing sent, no pop-up, tried again by itself; a half-written
        # file is read again; a new item is known to the next request without connecting again
        from ..session import QBConnectError
        busy_open, tries = app.open_qb, []

        def busy(path=None):
            tries.append(1)
            if len(tries) < 3:
                raise QBConnectError("Opening the company file", 0x80040414, "window open")
            return busy_open(path)

        ag.RETRY_S, app.open_qb, seen_msgs = 0.2, busy, len(msgs)
        rec = {"kind": "invoice", "customer": "MCB Bank", "date": "31/10/2026", "ref": "R-1",
               "lines": [{"item": "Bank Discount Receivable", "amount": "5"}]}
        half = os.path.join(agent_dir, "Inbox", "half.json")
        with open(os.path.join(agent_dir, "Inbox", "busy1.json"), "w") as f:
            json.dump({"request_id": "busy1", "records": [rec]}, f)
        with open(half, "w") as f:
            f.write('{"request_id": "half",')
        stamp = os.path.getmtime(half)
        ag.auto_var.set(True)
        ag.scan(quiet=True)
        with open(half, "w") as f:
            json.dump({"request_id": "half", "queries": ["open_bills"]}, f)
        os.utime(half, (stamp, stamp))
        with open(os.path.join(agent_dir, "Inbox", "new1.json"), "w") as f:
            json.dump({"request_id": "new1", "records": [
                {"kind": "vendor", "name": "New Shop"},
                {"kind": "cheque", "bank": "Petty Cash", "date": "31/10/2026", "payee": "New Shop",
                 "lines": [{"kind": "Expense", "target": "Freight", "amount": "5"}]}]}, f)
        t0 = time.time()
        while time.time() - t0 < 40 and not all(os.path.exists(os.path.join(
                agent_dir, "Results", f"{x}.result.json")) for x in ("busy1", "half", "new1")):
            app.update()
            time.sleep(0.02)
        wait()
        for x in ("busy1", "new1"):
            r = json.load(open(os.path.join(agent_dir, "Results", f"{x}.result.json")))
            assert all(e["status"] == "Added" for e in r["entries"]), r
        assert os.path.exists(os.path.join(agent_dir, "Results", "half.result.json")), "half-written file not read again"
        assert len(tries) >= 3 and len(msgs) == seen_msgs and "New Shop" in app.lists.vendors, (tries, msgs[seen_msgs:])
        app.open_qb, ag.RETRY_S = busy_open, type(ag).RETRY_S
        ag.auto_var.set(False)
        note("agent retry ok")
        # read-only question: answered without asking; write requests are refused
        q = {"request_id": "q1", "title": "open bills", "queries": [
            "open_bills", "account_balances",
            {"name": "sneaky", "qbxml": "<BillAddRq><BillAdd/></BillAddRq>"},
            {"name": "vendors", "qbxml": "<VendorQueryRq><MaxReturned>5</MaxReturned></VendorQueryRq>"}]}
        with open(os.path.join(agent_dir, "Inbox", "q1.json"), "w") as f:
            json.dump(q, f)
        ag.scan(quiet=True)
        t0 = time.time()
        while time.time() - t0 < 30 and not os.path.exists(os.path.join(agent_dir, "Results", "q1.result.json")):
            app.update()
            time.sleep(0.05)
        wait()
        qa = json.load(open(os.path.join(agent_dir, "Results", "q1.result.json")))["answers"]
        assert qa["open_bills"]["count"] == 2 and qa["open_bills"]["rows"][0]["ref"] == "INV-9", qa
        assert "error" in qa["sneaky"] and "qbxml_answer" in qa["vendors"], qa
        note("agent questions ok")
        # two companies: requests for the other company switch the file, and nothing goes back and forth
        app.settings["company_files"] = [
            {"label": "A", "path": app.lists.file_path, "company": "Arcadian Cafe"},
            {"label": "V", "path": r"D:\Test\DEMO2.qbw", "company": "AVERTICAL"}]
        app._fill_company_list()

        def two(n):
            rec = {"kind": "invoice", "customer": "MCB Bank", "date": "03/11/2026", "ref": f"SW-{n}",
                   "cls": "Store 1", "lines": [{"item": "Bank Discount Receivable", "amount": "10"}]}
            for co in ("Arcadian Cafe", "AVERTICAL"):
                with open(os.path.join(agent_dir, "Inbox", f"sw{n}-{co[:2]}.json"), "w") as f:
                    json.dump({"request_id": f"sw{n}-{co}", "title": "sw", "company": co, "records": [rec]}, f)
            with open(os.path.join(agent_dir, "Inbox", f"sw{n}-q.json"), "w") as f:
                json.dump({"request_id": f"sw{n}-q", "company": "AVERTICAL", "queries": ["open_bills"]}, f)

        ag.auto_var.set(True)
        ag._auto_changed()
        ag.switch_var.set(True)
        ag._switch_changed()
        two(1)
        t0 = time.time()
        while time.time() - t0 < 40 and not all(os.path.exists(os.path.join(agent_dir, "Results", f"sw1-{x}.result.json"))
                                                for x in ("Ar", "AV", "q")):
            app.update()
            time.sleep(0.02)
        wait()
        for x, co in (("Ar", "Arcadian Cafe"), ("AV", "AVERTICAL"), ("q", "AVERTICAL")):
            r = json.load(open(os.path.join(agent_dir, "Results", f"sw1-{x}.result.json")))
            assert r["company"] == co and r.get("added", 1) == 1, r
        assert app.lists.company == "AVERTICAL"
        # the other file cannot be opened: stay connected, keep the request, no pop-up
        from ..session import QBConnectError
        real_open = app.open_qb

        def closed(path=None):
            if path and "DEMO2" not in path:
                raise QBConnectError("Opening the company file", 0x80040416, "other file open")
            return real_open(path)

        app.open_qb = closed
        two(2)
        t0 = time.time()
        while time.time() - t0 < 12:
            app.update()
            time.sleep(0.02)
        wait()
        assert app.lists.company == "AVERTICAL" and os.path.exists(os.path.join(agent_dir, "Inbox", "sw2-Ar.json"))
        assert os.path.exists(os.path.join(agent_dir, "Results", "sw2-AV.result.json"))
        app.open_qb = real_open
        ag._switch_wait = 0
        t0 = time.time()
        while time.time() - t0 < 30 and not os.path.exists(os.path.join(agent_dir, "Results", "sw2-Ar.result.json")):
            app.update()
            time.sleep(0.02)
        wait()
        assert json.load(open(os.path.join(agent_dir, "Results", "sw2-Ar.result.json")))["company"] == "Arcadian Cafe"
        ag.auto_var.set(False)
        ag._auto_changed()
        ag.switch_var.set(False)
        ag._switch_changed()
        note("company switching ok")
        # remove the agent's invoice from the count below
        with open(storage.LOG_FILE, encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
        with open(storage.LOG_FILE, "w", encoding="utf-8-sig") as f:
            f.write("\n".join(ln for ln in lines if ",Agent" not in ln) + "\n")

        inv = tabs["InvoiceTab"]
        inv.f.set("customer", "MCB Bank")
        inv.f.set("ref", "DC-OCT")
        inv.grid.set_row(inv.grid.rows[0], {"amount": "45250.50"})
        inv.save()
        wait()

        bill = tabs["BillTab"]
        bill.f.set("vendor", "Pepsi Co")
        bill.f.set("ref", "INV-1")
        bill.grid.set_row(bill.grid.rows[0], {"kind": "Item", "target": "7Up 1.5ltr", "qty": "24", "rate": "110"})
        bill.grid.set_row(bill.grid.rows[1], {"kind": "Expense", "target": "Freight", "amount": "500"})
        bill.save()
        wait()

        chq = tabs["ChequeTab"]
        chq.f.set("bank", "MCB Gulberg")
        chq.f.set("payee", "Pepsi Co")
        chq.f.set("ref", "123")
        chq.grid.set_row(chq.grid.rows[0], {"target": "Freight", "amount": "99"})
        chq.save()
        wait()

        je = tabs["JournalTab"]
        je.grid.set_row(je.grid.rows[0], {"account": "Bank Charges", "debit": "150"})
        je.grid.set_row(je.grid.rows[1], {"account": "MCB Gulberg", "credit": "150"})
        je.save()
        wait()

        dep = tabs["DepositTab"]
        dep.f.set("account", "MCB Gulberg")
        dep.grid.set_row(dep.grid.rows[0], {"from_account": "Sales", "amount": "1000"})
        dep.save()
        wait()

        tr = tabs["TransferTab"]
        tr.f.set("from_account", "MCB Gulberg")
        tr.f.set("to_account", "Petty Cash")
        tr.f.set("amount", "5000")
        tr.save()
        wait()

        it = tabs["ItemTab"]
        it.f.set("type", "Service")
        it.update_fields()
        it.f.set("name", "Pest Control")
        it.g.set("income_account", "Freight")
        it.save()
        wait()

        ven = tabs["VendorTab"]
        ven.f.set("name", "Coca Cola")
        ven.save()
        wait()

        acc = tabs["AccountTab"]
        acc.f.set("name", "Gas Bill")
        acc.save()
        wait()

        cus = tabs["CustomerTab"]
        cus.f.set("name", "UBL Bank")
        cus.save()
        wait()

        pb = tabs["PayBillsTab"]
        pb.vf.set("vendor", "pepsi co")
        pb.load_bills()
        wait()
        assert len(pb.bills) == 2, "open bills not shown"
        pb.mark_all(True)
        pb.f.set("bank", "MCB Gulberg")
        pb.f.set("ref", "777")
        pb.save()
        wait()

        # a mistake must be caught before posting
        bad = tabs["TransferTab"]
        bad.f.set("from_account", "MCB Gulberg")
        bad.f.set("to_account", "MCB Gulberg")
        bad.f.set("amount", "1")
        import tkinter.messagebox as mb
        caught = []
        orig = mb.showerror
        mb.showerror = lambda t, m, **k: caught.append(m)
        bad.save()
        mb.showerror = orig
        assert caught and "cannot be the same" in caught[0], caught

        errors = [m for m in msgs if m[0] == "error"]
        assert not errors, errors
        log = storage.read_log()
        added = [r for r in log if r[7] == "Added"]
        note(f"saved: {len(added)} records -> " + ", ".join(sorted({r[2] for r in added})))
        assert len(added) == 11, f"expected 11 added, got {len(added)}: {log}"

        tpl = os.path.join(os.environ["APPDATA"], "tpl.xlsx")
        from .. import importer
        importer.make_template(tpl, app.lists)
        note("template ok")
        app.destroy()
        note("SELFTEST OK")
    except Exception:
        import traceback
        ok = False
        note("SELFTEST FAILED\n" + traceback.format_exc())
    text = "\n".join(out)
    try:
        with open("selftest.txt", "w", encoding="utf-8") as f:
            f.write(text)
    except OSError:
        pass
    print(text)
    return 0 if ok else 1
