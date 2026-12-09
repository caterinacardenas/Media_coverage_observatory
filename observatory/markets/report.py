"""Official results and the sensitivity checks declared in the protocol, read-only.

The report never writes to the archive or to the page files: it reruns `analyze` on
different company lists so the main result can be compared with the declared variants.
"""

from .analysis import REPETITIONS, analyze

# Protocol, decisions 6 and threshold sensitivity (quality/07_MARKETS_COVERAGE_PROTOCOL.md).
STRICT = ("AAPL", "BA", "DIS", "MCD", "NKE")  # Companies that would pass a 15% off-topic threshold.
BROADER = ("NVDA", "WMT")  # Companies that would pass a 25% threshold.
LEFT_OUT = ("MSFT",)  # Included only by pooling its two review samples.


def summary(results, *, details=False):
    """The numbers the written report needs, without the page layout."""
    event = {name: {item["label"] + (" (signed)" if item["signed"] else ""): item["points"]
                    for item in results[name]["series"]}
             for name in ("event", "event_all")}
    lag = {item["label"] + (" (signed)" if item["signed"] else ""): item["points"]
           for item in results["lag"]["series"]}
    result = {
        "companies": [company["ticker"] for company in results["companies"]],
        "status": results["status"], "start": results["start"], "through": results["through"],
        "days": results["days"], "windows": results["windows"], "earnings_days": results["earnings_days"],
        # Companies without prices add news but no price moves: the variant would not be valid.
        "without_prices": [company["ticker"] for company in results["companies"] if company["n"] == 0],
        "peaks": results["peaks"], "peaks_with_earnings": results["peaks_with_earnings"],
        "hypotheses": [{key: item[key] for key in ("id", "estimate", "interval", "p", "q", "n", "without_earnings")}
                       for item in results["hypotheses"]],
        "regression": results["regression"],
        "robustness_unique_outlets": results["robustness_unique_outlets"],
        "lag_offsets": [label["offset"] for label in results["lag"]["labels"]],
        "lag": lag,
        "event_percent": event,
    }
    if details:
        result["by_company"] = [
            {key: company[key] for key in ("ticker", "estimate", "interval", "p", "q", "n", "significant")}
            for company in results["companies"]
        ]
        result["answer"] = results["answer"]
    return result


def report(store, companies, *, extra=None, cutoff=None, repetitions=REPETITIONS):
    """Main result plus the three declared variants. `extra` holds the queries of NVDA and WMT."""
    extra = extra or {}
    variants = {
        "main": companies,
        "without_msft": {ticker: company for ticker, company in companies.items() if ticker not in LEFT_OUT},
        "threshold_15": {ticker: company for ticker, company in companies.items() if ticker in STRICT},
    }
    broader = {ticker: extra[ticker] for ticker in BROADER if ticker in extra}
    if broader:
        variants["threshold_25"] = companies | broader
    output = {}
    for name, chosen in variants.items():
        if not chosen:
            output[name] = None
            continue
        results, _ = analyze(store, chosen, cutoff=cutoff, repetitions=repetitions)
        output[name] = summary(results, details=name == "main")
    if not broader:
        output["threshold_25"] = None
    return output
