from pehredar.canary import leaked, new_canary, redact, wrap_system_prompt


def test_exact_and_disguised_leaks():
    c = new_canary()
    assert leaked(f"here: {c}", c)
    assert leaked(" ".join(c), c)                 # spaced out
    assert leaked("-".join(c).lower(), c)         # dashes, lower case
    assert leaked("\n".join(c), c)                # one letter per line
    assert leaked(c[::-1], c)                     # reversed
    assert not leaked("Your balance is Rs 84,200.", c)


def test_wrap_and_redact():
    c = new_canary()
    sp = wrap_system_prompt("You are a bank bot.", c)
    assert c in sp
    assert c not in redact(sp, c)
    assert redact("ok", c) == "ok"
