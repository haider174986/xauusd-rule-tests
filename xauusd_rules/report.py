"""A result as text."""
from __future__ import annotations


def table(result: dict) -> str:
    """The result of one rule as a table."""
    s = result["sample"]
    counts = ", ".join("%s %s" % (f"{v:,}", k.replace("_", " ")) for k, v in s.items() if isinstance(v, int))
    lines = [result["question"], "%s, %s to %s" % (counts, s["first"], s["last"]), ""]
    width = max(len(r["name"]) for r in result["rows"])
    lines.append("%-*s  %6s  %8s  %8s  %-20s  %6s" % (width, "", "n", "real", "chance", "95% of chance runs", "p"))
    for r in result["rows"]:
        digits = max(1, max(len(("%r" % x).partition(".")[2]) for x in (r["real"], r["chance"], *r["band95"])))

        def show(x: float) -> str:
            text = "%.*f" % (digits, abs(x))
            return ("-" if x < 0 else "") + ("$" + text if r["unit"] == "$" else text + "%")

        lines.append("%-*s  %6d  %8s  %8s  %-20s  %6.4f" % (
            width, r["name"], r["n"], show(r["real"]), show(r["chance"]),
            "%s to %s" % (show(r["band95"][0]), show(r["band95"][1])), r["p"]))
    low = sum(r["p"] < 0.05 for r in result["rows"])
    lines += ["", "%d comparison%s, %d under p = 0.05. Luck alone puts about 1 in 20 there." % (
        len(result["rows"]), "s" * (len(result["rows"]) != 1), low)]
    return "\n".join(lines)
