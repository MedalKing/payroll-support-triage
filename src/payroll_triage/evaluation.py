"""Run dev or explicitly authorized held-out cases. Store per-case observations locally."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

from payroll_triage.leakage import audit
from payroll_triage.llm import DiskCache, LLMClient
from payroll_triage.privacy import REPORT_ID, redact
from payroll_triage.reasoning import Trace, diagnose, judge
from payroll_triage.retrieval import Index
from payroll_triage.schemas import ChecklistStep
from payroll_triage.systems import Ticket, load_eval_split, rules, train


def run(name, rows, *, final=False, profile="hosted", workers=1, client=None):
    index = Index() if name not in ("rules", "tfidf") else None
    client = client or LLMClient(profile=profile)
    models = {}
    if name == "tfidf":
        if final:
            models[0] = train()
        else:
            for fold in range(5):
                models[fold] = train({x.case.id for x in rows[fold::5]})

    def predict(pair):
        i, row = pair
        case = row.case
        ticket = Ticket.from_case(case)
        trace = Trace()
        start = perf_counter()
        if name == "rules":
            result = rules(ticket)
        elif name == "tfidf":
            result = models[0 if final else i % 5](ticket)
        else:
            result = diagnose(
                ticket,
                index,
                client,
                trace,
                agent=name in ("agent", "no-search"),
                retrieval=name != "no-search",
            )
        latency = round(1000 * (perf_counter() - start), 2)
        metadata = asdict(trace)
        metadata["replaced_steps"] = [
            json.loads(redact(s.model_dump_json())) for s in trace.replaced_steps
        ]
        return dict(
            id=case.id,
            language=case.language,
            quality=row.quality,
            truth=case.cause_ids,
            result=json.loads(redact(result.model_dump_json())),
            ms=latency,
            **metadata,
        )

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(predict, enumerate(rows)))


def model_steps(record):
    # The v1 judge measures model output, even if the UI shows a runbook fallback.
    return record.get("replaced_steps") or record["result"]["steps"]


def grade(client, records):
    cost = 0
    for start in range(0, len(records), 10):
        batch = records[start : start + 10]
        steps = [ChecklistStep.model_validate(step) for r in batch for step in model_steps(r)]
        votes, spent = judge(client, steps)
        cost += spent
        for r in batch:
            n = len(model_steps(r))
            r["votes"], votes = votes[:n], votes[n:]
    return cost


def metrics(records, threshold=0.0):
    from math import ceil
    from statistics import median

    known = abstained = correct = top1 = top3 = failures = 0
    votes = []
    recall = []
    for r in records:
        truth = set(r["truth"])
        result = r["result"]
        causes = result["causes"]
        pred = (
            [c["cause_id"] for c in causes]
            if causes and causes[0]["confidence"] >= threshold
            else []
        )
        if truth:
            known += 1
            top1 += bool(truth.intersection(pred[:1]))
            top3 += bool(truth.intersection(pred[:3]))
            found = {p.split("#")[0][3:] for p in r["retrieved"][:5]}
            recall.append(len(found & truth) / len(truth))
        if not pred and not r["failed"]:
            abstained += 1
            correct += not truth
        if pred:
            votes.extend(r.get("votes", []))
        failures += r["failed"]
    times = sorted(r["ms"] for r in records)
    n = len(records)
    return dict(
        n=n,
        top1=top1 / max(known, 1),
        top3=top3 / max(known, 1),
        precision=correct / max(abstained, 1),
        recall=correct / max(n - known, 1),
        failures=failures / n,
        check_fallbacks=sum(bool(r.get("replaced_steps")) for r in records),
        grounded=sum(votes) / len(votes) if votes else None,
        retrieval=sum(recall) / max(known, 1) if any(r["retrieved"] for r in records) else None,
        usd=sum(r["cost"] for r in records),
        median=median(times),
        p95=times[ceil(0.95 * n) - 1],
        cached=sum(r["cached"] for r in records),
    )


def table(scores):
    cols = [
        "n",
        "top1",
        "top3",
        "precision",
        "recall",
        "failures",
        "check_fallbacks",
        "grounded",
        "retrieval",
        "usd",
        "median",
        "p95",
        "cached",
        "leaks",
    ]
    lines = ["| System | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
    for name, row in scores.items():
        values = ["—" if row.get(k) is None else str(round(row[k], 4)) for k in cols]
        lines.append("| " + name + " | " + " | ".join(values) + " |")
    return "\n".join(lines) + "\n"


def compare(now, previous, check=False):
    for k in ("top1", "top3", "precision", "recall", "grounded", "retrieval", "failures"):
        if check and previous.get(k) is not None and now.get(k) is None:
            raise SystemExit(f"Missing metric: {k}")
        if previous.get(k) is None or now.get(k) is None:
            continue
        delta = now[k] - previous[k]
        print(f"{k} {delta:+.4f}")
        if check and (delta if k == "failures" else -delta) > 0.0200001:
            raise SystemExit(f"{k} regressed by over 2 percentage points")


SYSTEMS = ("rules", "tfidf", "rag", "agent")
RESULTS = Path("results")


class Replay(DiskCache):
    def __init__(self):
        self.payloads = json.loads((RESULTS / "responses.json").read_text())

    def get(self, namespace, key):
        if namespace != "chat" or key not in self.payloads:
            raise RuntimeError(f"Uncached request in offline evaluation: {key}")
        return self.payloads[key]

    def set(self, *args):
        raise RuntimeError("Read-only evaluation")


class Offline:
    def complete(self, **kwargs):
        raise RuntimeError("Offline evaluation cannot call a model")

    def embed(self, **kwargs):
        raise RuntimeError("Offline evaluation cannot call embeddings")


def replay_client():
    return LLMClient(
        # Frozen dev requests predate the simulator report-ID exception.
        redactor=lambda text: REPORT_ID.sub("ER-[HETU]", text),
        profile="hosted",
        cache=Replay(),
        chat_provider=Offline(),
        embed_provider=Offline(),
    )


def main():
    import argparse
    import subprocess
    from datetime import date

    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--system", choices=SYSTEMS)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--final", action="store_true")
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=1)
    parser.add_argument("--profile", choices=["local", "hosted"], default="local")
    args = parser.parse_args()
    if args.final and (args.system or args.check):
        parser.error("--final evaluates all systems once")
    final_path = RESULTS / "final-eval-v1.md"
    if args.final and final_path.exists():
        parser.error("Final results already exist")
    rows = load_eval_split("test" if args.final else "dev", final=args.final)
    RESULTS.mkdir(exist_ok=True)
    Path("out").mkdir(exist_ok=True)
    reports = {}
    judge_cost = 0
    client = replay_client() if args.check else LLMClient(profile=args.profile)
    leaks = audit(rows) if args.system not in ("rules", "tfidf") else None
    if leaks:
        raise SystemExit("Synthetic identifier reached the recording provider")
    for name in SYSTEMS if args.final or args.check else [args.system or "rules"]:
        path = RESULTS / f"{name}.json"
        is_llm = name in ("rag", "agent")
        records = run(name, rows, final=args.final, workers=args.workers, client=client)
        if args.final:
            # Keep raw predictions locally even if grading or reporting fails.
            Path(f"out/{name}-predictions.json").write_text(json.dumps(records))
        if is_llm:
            judge_cost += grade(client, records)
            if not args.check:
                suffix = "final" if args.final else "dev"
                Path(f"out/{name}-{suffix}.json").write_text(json.dumps(records))
        scores = metrics(records)
        scores["leaks"] = leaks if is_llm else None
        print(name, scores)
        if args.final:
            reports[name] = scores
            for key in ["language", "quality"]:
                for val in sorted({r[key] for r in records}):
                    subset = metrics([r for r in records if r[key] == val])
                    # A zero count across the entire audit also holds for every subset.
                    subset["leaks"] = scores["leaks"]
                    reports[f"{name} / {val}"] = subset
            continue
        old = subprocess.run(["git", "show", f"HEAD:{path}"], capture_output=True, text=True)
        if old.returncode == 0:
            compare(scores, json.loads(old.stdout), args.check)
        elif args.check:
            raise SystemExit("Missing committed scores")
        if not args.check:
            path.write_text(json.dumps(scores, indent=2) + "\n")
    if args.final:
        model = client.config.target_for("triage", profile=args.profile).model
        judge_model = client.config.target_for("judge", profile=args.profile).model
        with final_path.open("x") as f:
            f.write(
                f"# eval-v1 held-out run · {date.today()}\n\n"
                f"Triage {model}, judge {judge_model} (USD {judge_cost:.4f}). "
                "See [method](../docs/eval.md) for definitions.\n\n" + table(reports)
            )
    elif not args.check:
        scores = {
            n: json.loads((RESULTS / f"{n}.json").read_text())
            for n in SYSTEMS
            if (RESULTS / f"{n}.json").exists()
        }
        (RESULTS / "dev.md").write_text("# Development results\n\n" + table(scores))


if __name__ == "__main__":
    main()
