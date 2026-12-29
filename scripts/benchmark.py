import argparse
import csv
import json
import math
import statistics
import time
import urllib.request
import urllib.error

from datetime import datetime,timezone
from pathlib import Path


CASES=[
    ("healthy",{
        "cpu":20,
        "memory":30,
        "disk":40,
        "latency":50,
        "error_rate":0.5
    }),
    ("degraded",{
        "cpu":85,
        "memory":85,
        "disk":82,
        "latency":400,
        "error_rate":5
    }),
    ("critical",{
        "cpu":98,
        "memory":97,
        "disk":96,
        "latency":900,
        "error_rate":12
    })
]

MODEL_VERSION="1.0.0"

def send_request(url,index,timeout):
    expected,payload=CASES[index%len(CASES)]

    request=urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type":"application/json"},
        method="POST"
    )

    result={
        "expected":expected,
        "prediction":"",
        "confidence":None,
        "model_version":"",
        "http_status":None,
        "latency_ms":None,
        "inference_ms":None,
        "success":False,
        "correct":False,
        "error":""
    }

    start=time.perf_counter()

    try:
        with urllib.request.urlopen(request,timeout=timeout) as response:
            body=response.read(65536)
            result["latency_ms"]=(time.perf_counter()-start)*1000
            result["http_status"]=response.status

        data=json.loads(body)

        if not isinstance(data,dict):
            raise ValueError("Invalid response structure")

        prediction=data["prediction"]
        confidence=float(data["confidence"])
        version=data["model_version"]
        inference_ms=float(data["inference_ms"])

        result.update({
            "prediction":prediction,
            "confidence":confidence,
            "model_version":version,
            "inference_ms":inference_ms
        })

        if result["http_status"]!=200:
            raise ValueError("Unexpected HTTP status")

        if prediction not in {"healthy","degraded","critical"}:
            raise ValueError("Invalid prediction")

        if version!=MODEL_VERSION:
            raise ValueError("Unexpected model version")

        if not math.isfinite(confidence) or not 0<=confidence<=1:
            raise ValueError("Invalid confidence")

        if not math.isfinite(inference_ms) or inference_ms<0:
            raise ValueError("Invalid inference duration")

        result["success"]=True
        result["correct"]=prediction==expected

    except urllib.error.HTTPError as error:
        result["http_status"]=error.code
        result["error"]=str(error)
        error.close()

    except (OSError,ValueError,KeyError,TypeError) as error:
        result["error"]=str(error)

    if result["latency_ms"] is None:
        result["latency_ms"]=(time.perf_counter()-start)*1000

    result["latency_ms"]=round(result["latency_ms"],3)

    return result

def percentile(values,p):
    ordered=sorted(values)

    if not ordered:
        return None

    position=(len(ordered)-1)*p/100
    lower=math.floor(position)
    upper=math.ceil(position)

    return ordered[lower]+(
        ordered[upper]-ordered[lower]
    )*(position-lower)


def rounded(value):
    return round(value,3) if value is not None else None


def summarize(rows,elapsed):
    successful=[r for r in rows if r["success"]]
    latencies=[r["latency_ms"] for r in successful]
    inference=[r["inference_ms"] for r in successful]

    total=len(rows)
    successes=len(successful)
    correct=sum(r["correct"] for r in successful)

    return {
        "requests":total,
        "successful":successes,
        "failed":total-successes,
        "correct":correct,
        "error_rate_pct":rounded((total-successes)/total*100),
        "prediction_agreement_pct":rounded(
            correct/successes*100 if successes else None
        ),
        "elapsed_seconds":rounded(elapsed),
        "throughput_rps":rounded(successes/elapsed),
        "mean_latency_ms":rounded(
            statistics.mean(latencies) if latencies else None
        ),
        "p50_latency_ms":rounded(percentile(latencies,50)),
        "p95_latency_ms":rounded(percentile(latencies,95)),
        "p99_latency_ms":rounded(percentile(latencies,99)),
        "min_latency_ms":rounded(
            min(latencies) if latencies else None
        ),
        "max_latency_ms":rounded(
            max(latencies) if latencies else None        ),
        "std_latency_ms":rounded(
            statistics.pstdev(latencies) if latencies else None
        ),
        "mean_inference_ms":rounded(
            statistics.mean(inference) if inference else None
        ),
        "p95_inference_ms":rounded(percentile(inference,95))
    }

def write_csv(path,rows):
    with path.open("x",newline="") as file:
        writer=csv.DictWriter(
            file,fieldnames=list(rows[0].keys(),lineterminator="\n")
        )
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser=argparse.ArgumentParser(
        description="AI inference performance benchmark"
    )

    parser.add_argument(
        "--mode",required=True,
        choices=["native","docker","kubernetes"]
    )
    parser.add_argument("--url",required=True)
    parser.add_argument("--warmup",type=int,default=20)
    parser.add_argument("--requests",type=int,default=300)
    parser.add_argument("--runs",type=int,default=3)
    parser.add_argument("--timeout",type=float,default=5)
    parser.add_argument("--output-dir",default="results")

    args=parser.parse_args()

    if (
        args.warmup<0 or args.requests<1 or args.runs<1
        or not math.isfinite(args.timeout) or args.timeout<=0
    ):
        parser.error("Invalid benchmark configuration")

    output=Path(args.output_dir)
    output.mkdir(parents=True,exist_ok=True)

    raw_path=output/f"{args.mode}_requests.csv"
    summary_path=output/f"{args.mode}_summary.csv"

    if raw_path.exists() or summary_path.exists():
        parser.error("Benchmark output already exists")

    print("="*60)
    print("AI INFRASTRUCTURE PERFORMANCE BENCHMARK")
    print("="*60)
    print(f"Environment: {args.mode}")
    print(f"Warm-up requests: {args.warmup}")
    print(f"Requests per run: {args.requests}")
    print(f"Runs: {args.runs}")

    print("\nWarming up...")

    for i in range(args.warmup):
        result=send_request(args.url,i,args.timeout)

        if not result["success"] or not result["correct"]:
            print(f"Warm-up failed: {result}")
            return 2

    print("Warm-up complete")

    all_rows=[]
    summaries=[]
    total_elapsed=0

    for run in range(1,args.runs+1):
        print(f"\nRun {run}/{args.runs}")

        rows=[]
        start=time.perf_counter()

        for index in range(args.requests):
            result=send_request(args.url,index,args.timeout)

            rows.append({
                "mode":args.mode,
                "run":run,
                "request_id":index+1,
                "timestamp":datetime.now(timezone.utc).isoformat(),
                **result
            })

        elapsed=time.perf_counter()-start
        total_elapsed+=elapsed

        summary=summarize(rows,elapsed)

        summaries.append({
            "mode":args.mode,
            "run":run,
            **summary
        })

        all_rows.extend(rows)

        print(json.dumps(summary,indent=2))

    aggregate=summarize(all_rows,total_elapsed)

    summaries.append({
        "mode":args.mode,
        "run":"aggregate",
        **aggregate
    })

    write_csv(raw_path,all_rows)
    write_csv(summary_path,summaries)

    print("\nAGGREGATE RESULTS")
    print(json.dumps(aggregate,indent=2))

    print(f"\nRequest evidence: {raw_path}")
    print(f"Summary evidence: {summary_path}")

    if aggregate["failed"] or aggregate["correct"]!=len(all_rows):
        return 2

    return 0


if __name__=="__main__":
    raise SystemExit(main())
