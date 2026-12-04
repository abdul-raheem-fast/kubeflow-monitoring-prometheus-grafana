#!/usr/bin/env python
"""Upload the load-and-fail pipeline and create runs against Kubeflow Pipelines.

Examples:
  python run_pipeline.py --upload-only
  python run_pipeline.py --name healthy-run-1 --burn 180
  python run_pipeline.py --name failing-run-1 --burn 30 --fail --wait
"""
import argparse
import os
import sys
import time

from kfp import Client

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PACKAGE = os.path.join(HERE, "load_pipeline.yaml")
PIPELINE_NAME = "load-and-fail"
EXPERIMENT_NAME = "kubeflow-monitoring-lab"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=os.environ.get("KFP_HOST", "http://localhost:8888"))
    parser.add_argument("--package", default=DEFAULT_PACKAGE)
    parser.add_argument("--name", help="Run display name")
    parser.add_argument("--burn", type=int, default=180, help="CPU burn duration in seconds")
    parser.add_argument("--fail", action="store_true", help="Make the second step fail")
    parser.add_argument("--upload-only", action="store_true")
    parser.add_argument("--wait", action="store_true", help="Wait for the run to finish")
    parser.add_argument("--timeout", type=int, default=900)
    args = parser.parse_args()

    client = Client(host=args.host)
    print("KFP health:", client.get_kfp_healthz().to_dict())

    if not os.path.exists(args.package):
        sys.exit(f"Pipeline package not found: {args.package}")

    pipeline_id = client.get_pipeline_id(PIPELINE_NAME)
    if pipeline_id is None:
        pipeline = client.upload_pipeline(
            pipeline_package_path=args.package,
            pipeline_name=PIPELINE_NAME,
            description="CPU burn step followed by an optional failing step (monitoring lab)",
        )
        pipeline_id = pipeline.pipeline_id
        print(f"Uploaded pipeline {PIPELINE_NAME}: {pipeline_id}")
    else:
        print(f"Reusing pipeline {PIPELINE_NAME}: {pipeline_id}")

    if args.upload_only:
        return 0

    if not args.name:
        sys.exit("--name is required unless --upload-only is used")

    try:
        experiment = client.create_experiment(name=EXPERIMENT_NAME)
    except Exception:
        # The experiment already exists; find its id instead.
        experiment = None
    if experiment is not None:
        experiment_id = experiment.experiment_id
        print(f"Created experiment {EXPERIMENT_NAME}: {experiment_id}")
    else:
        found = client.get_experiment(experiment_name=EXPERIMENT_NAME)
        experiment_id = found.experiment_id
        print(f"Using existing experiment {EXPERIMENT_NAME}: {experiment_id}")

    run = client.run_pipeline(
        experiment_id=experiment_id,
        job_name=args.name,
        pipeline_id=pipeline_id,
        params={"burn_seconds": args.burn, "should_fail": args.fail},
    )
    print(f"RUN_ID={run.run_id}")
    print(f"RUN_NAME={args.name}")
    print(f"UI_URL=http://localhost:8080/#/runs/details/{run.run_id}")

    if args.wait:
        started = time.time()
        result = client.wait_for_run_completion(run_id=run.run_id, timeout=args.timeout, sleep_duration=10)
        elapsed = round(time.time() - started, 1)
        state = getattr(result.state, "value", result.state)
        print(f"RUN_STATE={state} elapsed={elapsed}s")
        return 0 if str(state).upper().endswith("SUCCEEDED") else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
