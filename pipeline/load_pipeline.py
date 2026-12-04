from kfp import dsl, compiler

@dsl.component(base_image="python:3.11-slim")
def burn_cpu(seconds: int) -> str:
    import time
    end = time.time() + seconds
    n = 0
    while time.time() < end:
        n += sum(i * i for i in range(10000))
    return f"done after {seconds}s"

@dsl.component(base_image="python:3.11-slim")
def maybe_fail(should_fail: bool) -> str:
    if should_fail:
        raise RuntimeError("Intentional failure for the monitoring lab")
    return "ok"

@dsl.pipeline(name="load-and-fail")
def load_and_fail(burn_seconds: int = 120, should_fail: bool = False):
    burn = burn_cpu(seconds=burn_seconds)
    maybe_fail(should_fail=should_fail).after(burn)

if __name__ == "__main__":
    import os
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "load_pipeline.yaml")
    compiler.Compiler().compile(load_and_fail, out)
