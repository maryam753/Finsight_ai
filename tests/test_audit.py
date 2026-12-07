from app.agents.audit import audit_answer

EV = {
    "F1": "TSLA net income, fiscal 2024: 7,091,000,000 USD (database)",
    "F2": "AMZN revenue, 2023 to 2024: change +63,174,000,000 USD (+10.99%), calculated in Python "
          "from 574,785,000,000 and 637,959,000,000",
    "P1": "Consolidated $ 574,785 $ 637,959 (in millions). Sales increased 11% in 2024.",
}


def test_exact_number_is_supported():
    out = audit_answer("Net income was $7,091,000,000 [F1].", EV)
    assert out["checked"] == 1 and out["unsupported"] == [] and out["uncited"] == []


def test_rounded_number_is_supported():
    assert audit_answer("Net income was $7.09 billion [F1].", EV)["unsupported"] == []


def test_invented_number_is_flagged():
    assert len(audit_answer("Net income was $8.5 billion [F1].", EV)["unsupported"]) == 1


def test_number_cited_to_the_wrong_source_is_flagged():
    assert len(audit_answer("Revenue grew 10.99% [F1].", EV)["unsupported"]) == 1


def test_percent_is_supported_by_its_own_source():
    assert audit_answer("Revenue grew 10.99% [F2].", EV)["unsupported"] == []


def test_table_in_millions_matches_a_billions_answer():
    assert audit_answer("Revenue was $637.959 billion [P1].", EV)["unsupported"] == []


def test_years_and_markers_are_ignored():
    out = audit_answer("In fiscal 2024 net income was $7,091,000,000 [F1].", EV)
    assert out["checked"] == 1 and out["unsupported"] == []


def test_form_name_is_not_a_number():
    assert audit_answer("The 10-K says net income was $7,091,000,000 [F1].", EV)["checked"] == 1


def test_number_without_a_citation_is_flagged():
    out = audit_answer("Net income was $7,091,000,000.", EV)
    assert len(out["uncited"]) == 1


def test_sentence_without_numbers_is_not_checked():
    assert audit_answer("Management cites lower prices [P1].", EV)["checked"] == 0
def test_us_abbreviation_does_not_split_a_sentence():
    ev = {"P1": "net income decreased primarily due to releasing $6.54 billion of our valuation allowance"}
    answer = ("Management said the fall was due to releasing $6.54 billion of its valuation allowance "
              "associated with U.S. federal and state deferred tax assets in the fourth quarter of 2023 [P1].")
    out = audit_answer(answer, ev)
    assert out["checked"] == 1 and out["uncited"] == [] and out["unsupported"] == []


def test_real_sentence_ends_still_split():
    out = audit_answer("Net income was $7,091,000,000 [F1]. Revenue grew 10.99%.", EV)
    assert len(out["uncited"]) == 1