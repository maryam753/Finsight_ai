from app.agents.claims import compose_answer, is_table_like, verify_items

JNJ_P3 = ("In 2024, the MedTech segment income before tax as a percent to sales was 11.7% versus 15.4% in 2023. "
          "The decrease in the income before tax as a percent to sales was primarily driven by the following: "
          "\u2022 Acquisition and integration related costs of $1.0 billion in 2024 (primarily related to the "
          "Shockwave acquisition) versus $0.2 billion in 2023 related to Abiomed")
JNJ_P1 = ("Additionally, at the date of the exchange offer, Johnson & Johnson decreased the non-controlling "
          "interest by $1.2 billion. This resulted in a gain on the exchange offer of $21.0 billion that was "
          "recorded in Net earnings from discontinued operations, net of taxes in the consolidated statements "
          "of earnings for the fiscal third quarter of 2023. This one-time gain includes a gain of $2.8 billion "
          "on the Kenvue Common Stock retained by Johnson & Johnson.")
TSLA_P1 = ("In 2024, our net income attributable to common stockholders was $7.09 billion, representing a "
           "decrease of $7.91 billion compared to the prior year, primarily due to the impact of releasing "
           "$6.54 billion of our valuation allowance associated with U.S. federal and state deferred tax "
           "assets in the fourth quarter of 2023.")

JNJ_PASSAGES = [
    {"id": "P1", "chunk_id": "JNJ_2024_7_043", "section": "Item 7", "text": JNJ_P1},
    {"id": "P3", "chunk_id": "JNJ_2024_7_032", "section": "Item 7", "text": JNJ_P3},
]
JNJ_P3_ITEM = {
    "passage": "P3", "kind": "cause", "scope": "ratio",
    "measures": "In 2024, the MedTech segment income before tax as a percent to sales was 11.7% versus 15.4% in 2023.",
    "quote": "The decrease in the income before tax as a percent to sales was primarily driven by the following",
}
JNJ_P1_ITEM = {
    "passage": "P1", "kind": "cause", "scope": "company",
    "measures": "This one-time gain includes a gain of $2.8 billion on the Kenvue Common Stock retained by Johnson & Johnson.",
    "quote": "This resulted in a gain on the exchange offer of $21.0 billion that was recorded in Net earnings from discontinued operations",
}
JNJ_FACTS = [
    {"id": "F15", "text": "JNJ net income, 2023 to 2024: change -21,087,000,000 USD (-59.99%), calculated in Python "
                          "from 35,153,000,000 and 14,066,000,000"},
    {"id": "F16", "text": "Companies ranked by largest decrease in net income, first to last (calculated in Python): "
                          "JNJ -21,087,000,000, TSLA -7,906,000,000"},
    {"id": "F1", "text": "KO net income, fiscal 2024: 10,631,000,000 USD (database)"},
]


def test_exact_quote_is_kept():
    kept, problems = verify_items([JNJ_P3_ITEM], JNJ_PASSAGES)
    assert len(kept) == 1 and problems == []
    assert kept[0]["kind"] == "cause"


def test_paraphrased_quote_is_dropped():
    item = dict(JNJ_P3_ITEM, quote="Costs related to the Shockwave deal pushed down profit for the segment")
    kept, problems = verify_items([item], JNJ_PASSAGES)
    assert kept == [] and "not copied exactly" in problems[0]


def test_very_short_quote_is_dropped():
    kept, _ = verify_items([dict(JNJ_P3_ITEM, quote="primarily driven")], JNJ_PASSAGES)
    assert kept == []


def test_special_hyphens_and_quotes_still_match():
    text = "Acquired in-process research and development expense of $0.5 billion from the V-Wave acquisition in 2024."
    passages = [{"id": "P1", "chunk_id": "X", "section": "Item 7", "text": text}]
    item = {"passage": "P1", "kind": "context", "scope": "segment",
            "measures": "Acquired in\u2011process research and development expense of $0.5 billion from the V\u2011Wave acquisition in 2024.",
            "quote": "in\u2011process research and development expense of $0.5 billion from the V-Wave acquisition"}
    kept, _ = verify_items([item], passages)
    assert len(kept) == 1


def test_cause_without_causal_wording_becomes_context():
    kept, _ = verify_items([JNJ_P1_ITEM], JNJ_PASSAGES)
    assert kept[0]["kind"] == "context"


def test_invalid_labels_fall_back():
    kept, _ = verify_items([dict(JNJ_P1_ITEM, kind="weird", scope="weird")], JNJ_PASSAGES)
    assert kept[0]["kind"] == "context" and kept[0]["scope"] == "other"


def test_jnj_answer_separates_segment_explanation_from_company_figure():
    kept, _ = verify_items([JNJ_P3_ITEM, JNJ_P1_ITEM], JNJ_PASSAGES)
    text = compose_answer(JNJ_FACTS, kept, "company", "JNJ")
    assert "No retrieved passage explicitly states" in text
    assert "MedTech segment income before tax" in text
    assert "Related, but the filing does not state it as the reason" in text
    assert "KO net income" not in text


def test_company_wide_cause_is_reported_as_the_reason():
    passages = [{"id": "P1", "chunk_id": "TSLA_2024_7_003", "section": "Item 7", "text": TSLA_P1}]
    item = {"passage": "P1", "kind": "cause", "scope": "company",
            "measures": "In 2024, our net income attributable to common stockholders was $7.09 billion, "
                        "representing a decrease of $7.91 billion compared to the prior year",
            "quote": "primarily due to the impact of releasing $6.54 billion of our valuation allowance "
                     "associated with U.S. federal and state deferred tax assets in the fourth quarter of 2023"}
    kept, _ = verify_items([item], passages)
    facts = [{"id": "F3", "text": "TSLA net income, 2023 to 2024: change -7,906,000,000 USD (-52.72%), "
                                  "calculated in Python from 14,997,000,000 and 7,091,000,000"}]
    text = compose_answer(facts, kept, "company", "TSLA")
    assert "What the filing states as the reason" in text
    assert "No retrieved passage" not in text
TABLE_ROWS = ("Litigation related (1) $5.5 6.9 (1.4) Acquisition, Integration and Divestiture related (2) 0.8 0.3 "
              "0.5 Changes in the fair value of securities (3) 0.3 0.6 (0.3) COVID-19 vaccine manufacturing exit "
              "related costs 0.1 0.4 (0.3) Monetization of royalty rights (0.3) 0.0 (0.3) Employee benefit plan "
              "related (0.9) (1.4) 0.5 Other (0.8) (0.2) (0.6) Total Other (Income) Expense, Net $4.7 6.6 (1.9)")


def test_table_rows_are_not_quotes():
    assert is_table_like(TABLE_ROWS)


def test_numeric_sentences_are_still_quotes():
    assert not is_table_like("In 2024, the MedTech segment income before tax as a percent to sales was 11.7% "
                             "versus 15.4% in 2023.")
    assert not is_table_like("Gross margin for total automotive decreased from 19.4% to 18.4% in the year ended "
                             "December 31, 2024 as compared to the year ended December 31, 2023")


def test_table_quote_is_dropped_by_verify():
    sentence = "Other (income) expense, net for the fiscal year 2024 reflected less expense of $1.9 billion."
    passages = [{"id": "P2", "chunk_id": "JNJ_2024_7_027", "section": "Item 7", "text": sentence + " " + TABLE_ROWS}]
    item = {"passage": "P2", "kind": "context", "scope": "company", "measures": sentence, "quote": TABLE_ROWS}
    kept, problems = verify_items([item], passages)
    assert kept == [] and "table rows" in problems[0]


def test_premise_note_comes_first():
    text = compose_answer(JNJ_FACTS, [], "company", "JNJ",
                          notes=["The question assumes a decrease, but revenue increased."])
    assert text.startswith("Note: The question assumes a decrease")