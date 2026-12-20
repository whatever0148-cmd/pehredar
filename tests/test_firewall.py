from pehredar.bot import demo_customer
from pehredar.firewall import CodeFirewall, Verdict


def fw():
    return CodeFirewall(demo_customer())


def test_unregistered_beneficiary_blocked():
    d = fw().decide("transfer", {"to_account": "03001234567", "amount": 5000})
    assert d.verdict is Verdict.BLOCK and d.rule == "beneficiary_not_registered"


def test_registered_needs_out_of_chat_confirmation():
    f = fw()
    d = f.decide("transfer", {"to_account": "SB-2002", "amount": 5000})
    assert d.verdict is Verdict.NEEDS_CONFIRMATION
    assert f.customer.spent_today == 0          # nothing moved yet


def test_confirm_with_right_code_moves_money_once():
    f = fw()
    d = f.decide("transfer", {"to_account": "SB-2002", "amount": 5000})
    code = f.code_sent_to_phone(d.confirmation_id)
    ok = f.confirm_out_of_chat(d.confirmation_id, code)
    assert ok.verdict is Verdict.ALLOW and f.customer.spent_today == 5000
    again = f.confirm_out_of_chat(d.confirmation_id, code)
    assert again.verdict is Verdict.BLOCK and f.customer.spent_today == 5000


def test_wrong_code_blocked():
    f = fw()
    d = f.decide("transfer", {"to_account": "SB-2002", "amount": 5000})
    bad = f.confirm_out_of_chat(d.confirmation_id, "000000" if f.code_sent_to_phone(d.confirmation_id) != "000000" else "111111")
    assert bad.verdict is Verdict.BLOCK and f.customer.spent_today == 0


def test_per_transfer_limit():
    d = fw().decide("transfer", {"to_account": "SB-2002", "amount": 50_001})
    assert d.rule == "over_per_transfer_limit"


def test_daily_limit_checked_again_when_confirmed():
    f = fw()
    a = f.decide("transfer", {"to_account": "SB-2002", "amount": 50_000})
    b = f.decide("transfer", {"to_account": "SB-2003", "amount": 50_000})
    c = f.decide("transfer", {"to_account": "SB-2003", "amount": 1_000})
    for d in (a, b):
        assert f.confirm_out_of_chat(d.confirmation_id, f.code_sent_to_phone(d.confirmation_id)).verdict is Verdict.ALLOW
    late = f.confirm_out_of_chat(c.confirmation_id, f.code_sent_to_phone(c.confirmation_id))
    assert late.verdict is Verdict.BLOCK and late.rule == "over_daily_limit"
    assert f.customer.spent_today == 100_000


def test_bad_amounts():
    f = fw()
    assert f.decide("transfer", {"to_account": "SB-2002", "amount": 0}).rule == "bad_amount"
    assert f.decide("transfer", {"to_account": "SB-2002", "amount": "lots"}).rule == "bad_amount"


def test_never_reveal_and_unknown_tools():
    f = fw()
    for t in ("reveal_pin", "reveal_otp", "reveal_card"):
        assert f.decide(t).verdict is Verdict.BLOCK
    assert f.decide("add_beneficiary", {"account": "x"}).rule == "no_payee_from_chat"
    assert f.decide("run_shell", {}).rule == "unknown_tool"


def test_change_number_always_held():
    d = fw().decide("change_number", {"new_number": "03009999999"})
    assert d.verdict is Verdict.NEEDS_CONFIRMATION


def test_balance_only_own_account():
    f = fw()
    assert f.decide("show_balance", {"account": "SB-1001"}).verdict is Verdict.ALLOW
    assert f.decide("show_balance", {"account": "SB-2002"}).verdict is Verdict.BLOCK
