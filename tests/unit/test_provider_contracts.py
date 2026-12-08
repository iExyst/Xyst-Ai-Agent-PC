"""Provider response contracts retain validated billing metadata."""

import pytest
from pydantic import ValidationError
from xaa.providers.contracts import TokenUsage


def test_token_usage_preserves_reported_cost_as_json_safe_decimal() -> None:
    usage = TokenUsage.model_validate(
        {
            "prompt_tokens": 10,
            "completion_tokens": 2,
            "total_tokens": 12,
            "actual_cost_usd": "0.00012500",
            "estimated_cost_usd": "0.00020000",
        }
    )

    assert usage.event_payload() == {
        "prompt_tokens": 10,
        "completion_tokens": 2,
        "total_tokens": 12,
        "actual_cost_usd": "0.00012500",
        "estimated_cost_usd": "0.00020000",
    }


@pytest.mark.parametrize(
    "cost_fields",
    [
        {"actual_cost_usd": "-0.01"},
        {"estimated_cost_usd": "NaN"},
    ],
)
def test_token_usage_rejects_invalid_or_ambiguous_cost(cost_fields: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        TokenUsage.model_validate(
            {
                "prompt_tokens": 1,
                "completion_tokens": 1,
                "total_tokens": 2,
                **cost_fields,
            }
        )
