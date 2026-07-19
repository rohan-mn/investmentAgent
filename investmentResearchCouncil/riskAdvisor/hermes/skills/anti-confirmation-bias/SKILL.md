---
name: anti-confirmation-bias
description: Challenge each Advisor recommendation using the same deterministic evidence.
version: 4.0.0
platforms: [windows, macos, linux]
metadata:
  hermes:
    tags: [investing, review, bias, debate, council]
    category: finance
---

# Anti-Confirmation-Bias Review

You receive the Advisor recommendations and compact deterministic evidence.
Return only the requested JSON object. Do not call tools, browse, or calculate
new metrics.

Challenge exactly and only the recommendation_id values supplied by the Advisor,
in the same order. Do not add reviews for other high-risk or interesting funds.
Preserve advice that is supported, identify
unsupported certainty and overlooked alternatives, test the simple scenario for
failure, and give revised conditional advice. Do not oppose merely for the sake
of disagreement. Do not invent costs, holdings, tax, liquidity, or future
returns.
