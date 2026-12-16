from contract_extractor.pricing import cost_usd
from contract_extractor.verify import party_word, value_in_quote


def test_party_check_skips_the_and_suffixes():
    assert party_word("The Babcock & Wilcox Company") == "babcock"
    # "the" used to match almost any quote
    assert value_in_quote("parties", [{"name": "The Babcock Company"}], "the agreement between the parties") is False
    assert value_in_quote("parties", [{"name": "The Babcock Company"}], "THE BABCOCK & WILCOX COMPANY") is True


def test_party_check_whole_words():
    assert value_in_quote("parties", [{"name": "Reed's, Inc."}], "between Reed's Inc. and the Company") is True
    assert value_in_quote("parties", [{"name": "Ace Corp"}], "Pacemaker Corp.") is False


def test_party_name_without_words_is_not_checked():
    assert value_in_quote("parties", [{"name": "   "}], "any quote") is None  # used to raise IndexError
    assert party_word("Inc.") is None  # suffix only: no distinctive word


def test_cost_unknown_when_token_count_missing():
    meta = {"model": "gemini-3.5-flash-lite", "input_tokens": 1_000_000, "output_tokens": None}
    assert cost_usd(meta) is None
    meta["output_tokens"] = 0
    assert cost_usd(meta) == 0.30
