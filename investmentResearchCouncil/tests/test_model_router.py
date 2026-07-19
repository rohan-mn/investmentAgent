from investment_research_council.news_finder.model_router import (
    _is_free_model,
    _parameter_count_from_text,
)


def test_free_model_filter():
    assert _is_free_model(
        {
            "id": "vendor/model:free",
            "pricing": {"prompt": "0", "completion": "0", "request": "0"},
        }
    )
    assert not _is_free_model(
        {
            "id": "vendor/paid",
            "pricing": {"prompt": "0.000001", "completion": "0", "request": "0"},
        }
    )
    assert not _is_free_model(
        {
            "id": "openrouter/free",
            "pricing": {"prompt": "0", "completion": "0", "request": "0"},
        }
    )


def test_parameter_parser_uses_largest_total_size():
    assert _parameter_count_from_text("model-235b-a22b") == 235.0
    assert _parameter_count_from_text("A 70 billion parameter model") == 70.0
