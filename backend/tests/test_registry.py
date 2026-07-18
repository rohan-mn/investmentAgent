from app.registry import FUND_REGISTRY


def test_problematic_mfapi_entries_use_exact_codes() -> None:
    assert FUND_REGISTRY["motilal-nifty-smallcap-250"].source_id == "147623"
    assert FUND_REGISTRY["navi-us-total-market-fof"].source_id == "149830"
    assert FUND_REGISTRY["icici-prudential-liquid"].source_id == "120197"
    assert FUND_REGISTRY["hdfc-liquid"].source_id == "119091"


def test_sgb_is_informational_until_a_tranche_is_selected() -> None:
    sgb = FUND_REGISTRY["sgb-selected-tranche"]
    assert sgb.chartable is False
    assert sgb.source_id is None
