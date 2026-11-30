"""``dpdp eval`` (task 4.1) on made-up labels and made-up saved scans. No real site, no
model call."""

import json
from pathlib import Path

import pytest
from test_entail_gate import POLICY, FakeNli, fake_embed

from dpdp_lens import evaluation as ev
from dpdp_lens.cli import main
from dpdp_lens.dashboard import load_eval
from dpdp_lens.facts import Facts
from dpdp_lens.policy import llm, modes, patterns

LABELS = Path(__file__).parent / "eval_labels"
P, F, CD, NA = "pass", "fail", "cannot determine", "not applicable"


def test_hand_worked_label_set_gives_exactly_the_expected_numbers():
    """tests/eval_labels: asha and ravi, made-up domains, checks N2 and C5.

    Agreement on N2 (both labelled alpha..epsilon):
      asha  yes no no  yes na      ravi  yes no yes yes na
      raw = 4 of 5 = 0.8
      asha's answers: pass 2, fail 2, na 1; ravi's: pass 3, fail 1, na 1
      chance = (2*3 + 2*1 + 1*1) / 5^2 = 9/25 = 0.36
      kappa  = (0.8 - 0.36) / (1 - 0.36) = 0.44 / 0.64 = 0.6875
    C5: both say yes on alpha and beta: raw 1; chance = (2*2)/2^2 = 1, kappa 0/0 = None.

    Gold N2: gamma is disputed (left out). alpha P, beta F, delta P, epsilon NA, and
    asha alone on zeta F, eta F, theta "unclear" (CD). The tool says (gamma ignored):
      alpha P, beta F, delta F, epsilon CD, zeta F, eta P, theta CD
      labelled 7; applicable (label not na) 6; decided by the tool 5 (theta CD)
      coverage 5/6
      both decided: alpha (P,P) tn, beta (F,F) tp, delta (F,P) fp, zeta (F,F) tp,
      eta (P,F) fn  ->  tp 2, fp 1, fn 1, tn 1, n 5
      precision 2/3, recall 2/3, accuracy 3/5, wrong "present" 1 (eta)

    Wilson 95%, z = 1.96, z^2 = 3.8415:
      2 of 3: p .6667, z^2/n 1.2805; centre (.6667 + .6403)/2.2805 = .5731;
              half 1.96 * sqrt(.0741 + .1067)/2.2805 = .3654 -> .2077 to .9385
      3 of 5: centre (.6 + .3841)/1.7683 = .5566; half .3258  -> .2307 to .8824
      5 of 6: centre (.8333 + .3201)/1.6402 = .7032; half .2667 -> .4365 to .9699
      2 of 2: centre (1 + .9604)/2.9207 = .6712; half .3288  -> .3424 to 1
    The dev rows (alpha: blind no and assisted yes, beta: empty) never reach the test
    figures; in the dev set the blind "no" wins and the empty answer is no label.
    """
    ans = ev.answers(ev.load_labels(LABELS, "test"))
    truth, disputed = ev.gold(ans)
    assert disputed == {"N2": 1}
    agree = {a["check"]: a for a in ev.agreement(ans)}
    assert agree["N2"]["labellers"] == [1, 2] and agree["N2"]["sites"] == 5
    assert agree["N2"]["raw_agreement"] == 0.8
    assert agree["N2"]["kappa"] == pytest.approx(0.6875)
    assert agree["C5"]["raw_agreement"] == 1 and agree["C5"]["kappa"] is None

    tool = {
        (d + ".test", "N2"): v
        for d, v in [("alpha", P), ("beta", F), ("gamma", P), ("delta", F),
                     ("epsilon", CD), ("zeta", F), ("eta", P), ("theta", CD)]
    } | {("alpha.test", "C5"): P, ("beta.test", "C5"): P}  # fmt: skip
    n2 = ev.score(truth, tool, "N2")
    assert (n2["labelled"], n2["applicable"], n2["decided"], n2["n"]) == (7, 6, 5, 5)
    assert (n2["tp"], n2["fp"], n2["fn"], n2["tn"], n2["wrong_present"]) == (
        2,
        1,
        1,
        1,
        1,
    )
    assert n2["precision"] == n2["recall"] == pytest.approx(2 / 3)
    assert n2["accuracy"] == 0.6 and n2["coverage"] == pytest.approx(5 / 6)
    for got, want in [
        (n2["precision_ci"], (0.2077, 0.9385)),
        (n2["recall_ci"], (0.2077, 0.9385)),
        (n2["accuracy_ci"], (0.2307, 0.8824)),
        (n2["coverage_ci"], (0.4365, 0.9699)),
    ]:
        assert got == pytest.approx(want, abs=5e-5)
    assert n2["tool_by_label"]["cannot determine / not applicable"] == 1

    c5 = ev.score(truth, tool, "C5")
    assert c5["precision"] is None and c5["recall"] is None  # no fail on either side
    assert c5["accuracy"] == 1 and c5["coverage"] == 1
    assert c5["coverage_ci"] == pytest.approx((0.3424, 1.0), abs=5e-5)

    dev_truth, _ = ev.gold(ev.answers(ev.load_labels(LABELS, "dev")))
    assert dev_truth == {("alpha.test", "N2"): F}


def test_an_unknown_answer_stops(tmp_path):
    (tmp_path / "x.csv").write_text(
        "label_set,mode,labeller,domain,check_id,answer\ntest,blind,x,a.test,N1,maybe\n"
    )
    with pytest.raises(ValueError, match="maybe"):
        ev.load_labels(tmp_path, "test")


# --- end to end: saved scans, the source switch, the four modes, the files ---


# POLICY without its withdrawal line, which holds the only contact.
NO_CONTACT = "\n".join(line for line in POLICY.splitlines() if "withdraw" not in line)


def scan(root, name, target, policy=POLICY, page_contact=False):
    folder = root / name
    folder.mkdir(parents=True)
    contacts = [{"page_url": "/contact", "quotes": ["dpo@x"],
                 "evidence": [{"file": "contact.html"}]}] if page_contact else []  # fmt: skip
    page = {"evidence": [{"file": "home.html"}], "privacy_links": [],
            "data_contacts": contacts}  # fmt: skip
    facts = Facts(target=target, scan_date="2026-12-01", page=page)
    if policy:
        (folder / "policy.txt").write_text(policy, "utf-8")
        facts.policy = patterns.analyse(policy, "policy.txt")
    (folder / "facts.json").write_text(facts.model_dump_json(), "utf-8")


def labels(folder, label_set, rows):
    folder.mkdir(exist_ok=True)
    head = "label_set,mode,labeller,date,domain,check_id,answer,evidence_url,evidence,found_in,notes\n"  # fmt: skip
    body = "".join(
        f"{label_set},blind,asha,2026-12-01,{d},{c},{a},,,,\n" for d, c, a in rows
    )
    (folder / "asha.csv").write_text(head + body, "utf-8")


@pytest.fixture
def model(monkeypatch):
    """The model says B1 is present with a quote that is not in the text (invented)."""
    said = {c: llm.Answer(False) for c in llm.CHECKS}
    said["B1"] = llm.Answer(True, ["We will tell you of any breach within a day."])
    monkeypatch.setattr(llm, "ask", lambda client, text: said)
    monkeypatch.setattr(
        modes, "real_scorers", lambda: (FakeNli("withdraw"), fake_embed)
    )


def test_eval_command_end_to_end(tmp_path, model, capsys):
    scans, out = tmp_path / "scans", tmp_path / "eval"
    # N8: alpha's notice has a contact (privacy@example.in) and no page does; beta has
    # no notice text, only a contact page; gamma has neither (a fail).
    scan(scans, "a", "https://www.alpha.test/")
    scan(scans, "b", "https://beta.test/", policy=None, page_contact=True)
    scan(scans, "c", "https://gamma.test/", policy=NO_CONTACT)
    labels(tmp_path / "labels", "test", [
        ("alpha.test", "N8", "yes"), ("beta.test", "N8", "yes"), ("gamma.test", "N8", "no"),
        ("alpha.test", "B1", "no"), ("alpha.test", "N1", "no"), ("nowhere.test", "N1", "no"),
    ])  # fmt: skip
    argv = ["eval", "--set", "test", "--labels", str(tmp_path / "labels"),
            "--scans", str(scans), "--out", str(out)]  # fmt: skip
    assert main(argv) == 0

    metrics = json.loads((out / "test" / "metrics.json").read_text())
    assert metrics["label_set"] == "test" and metrics["note"] == "blind test labels"
    assert (metrics["sites_labelled"], metrics["sites_scanned"]) == (4, 3)
    # N8, fused: alpha pass (notice), beta pass (page), gamma fail: 3 of 3 right.
    assert (
        metrics["checks"]["N8"]["accuracy"] == 1 and metrics["checks"]["N8"]["n"] == 3
    )

    # RQ2 with the source switch. One source alone can confirm a contact but never rule
    # one out (the rule is "notice or page"): policy alone decides alpha only, page
    # alone beta only, fused all three.
    rq2 = json.loads((out / "test" / "rq2.json").read_text())["checks"]
    assert set(rq2["N8"]) == {"policy alone", "page alone", "fused"}
    assert set(rq2["N1"]) == {"page alone", "fused"}  # the N1 rule reads one source
    for name, decided in [("policy alone", 1), ("page alone", 1), ("fused", 3)]:
        x = rq2["N8"][name]
        assert (x["decided"], x["applicable"], x["accuracy"]) == (decided, 3, 1)

    # RQ3: the ungated llm mode takes the invented B1 quote: one wrong "present".
    rq3 = json.loads((out / "test" / "rq3.json").read_text())
    assert rq3["sites_all_modes"] == 3
    assert rq3["wrong_present_total"] == {
        "patterns": 0, "llm": 1, "llm+entail": 0, "combined": 0
    }  # fmt: skip
    b1 = rq3["checks"]["B1"]
    assert b1["llm+entail"]["decided"] == 0  # the gate rejected it: cannot determine
    assert b1["patterns"]["tn"] == 0 and b1["patterns"]["tp"] == 1

    # The dashboard reads checks.json with its own validator.
    got = load_eval(out / "checks.json")
    assert got.label_set == "test" and got.checks["N8"].precision == 1
    for name in ("precision-recall.svg", "rq2-accuracy.svg", "rq2-coverage.svg",
                 "rq3-wrong-present.svg", "agreement.json"):  # fmt: skip
        assert (out / "test" / name).is_file()
    # No site name in any result file or figure.
    for f in out.rglob("*"):
        if f.is_file():
            text = f.read_text()
            assert not any(d in text for d in ("alpha", "beta", "gamma", "nowhere"))


def test_dev_numbers_are_tuning_only_and_never_reach_the_dashboard(tmp_path, model):
    scans, out = tmp_path / "scans", tmp_path / "eval"
    scan(scans, "a", "https://alpha.test/")
    labels(tmp_path / "labels", "dev", [("alpha.test", "N8", "yes")])
    argv = ["eval", "--set", "dev", "--labels", str(tmp_path / "labels"),
            "--scans", str(scans), "--out", str(out)]  # fmt: skip
    assert main(argv) == 0
    metrics = json.loads((out / "dev" / "metrics.json").read_text())
    assert metrics["label_set"] == "dev" and metrics["note"] == ev.DEV_NOTE
    assert "dev, tuning only" in (out / "dev" / "precision-recall.svg").read_text()
    assert not (out / "checks.json").exists()
    # A test run asked for on dev-only labels finds nothing and writes nothing.
    assert main(argv[:2] + ["test"] + argv[3:]) == 1
    assert not (out / "checks.json").exists() and not (out / "test").exists()


def test_eval_never_asks_the_model(tmp_path, monkeypatch):
    """No stored reply: the model modes fall back, so the site is left out of RQ3; no
    request is sent (the client's chat refuses) and no budget is spent."""
    monkeypatch.setattr(
        modes, "real_scorers", lambda: (FakeNli("withdraw"), fake_embed)
    )
    scans = tmp_path / "scans"
    scan(scans, "a", "https://alpha.test/")
    labels(tmp_path / "labels", "test", [("alpha.test", "B1", "no")])
    results = ev.evaluate(tmp_path / "labels", scans, "test")
    assert results["rq3"]["sites_all_modes"] == 0
    assert results["rq3"]["sites_left_out"] == 1
    assert not (llm.STORE / "budget.json").exists()
