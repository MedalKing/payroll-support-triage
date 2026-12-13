"""Within-run modified z scores by pay component. Expose no names or amounts."""

from collections import defaultdict
from statistics import median

from pydantic import BaseModel


class Flag(BaseModel):
    slip: int
    component: str
    score: float


class Findings(BaseModel):
    flags: list[Flag]
    skipped: list[str]


def check_run_anomalies(run):
    groups = defaultdict(list)
    for i, slip in enumerate(run["payslips"], 1):
        for row in slip["rows"]:
            groups[row["pay_type"]].append((i, row["amount_cents"]))
    result = Findings(flags=[], skipped=[])
    for component, values in groups.items():
        centre = median(v for _, v in values)
        mad = median(abs(v - centre) for _, v in values)
        if len(values) < 5 or not mad:
            result.skipped.append(component)
            continue
        for slip, value in values:
            score = 0.67449 * (value - centre) / mad
            if abs(score) > 3.5:
                result.flags.append(Flag(slip=slip, component=component, score=round(score, 3)))
    return result
