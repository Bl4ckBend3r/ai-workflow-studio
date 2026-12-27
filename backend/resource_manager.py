"""Per-execution accounting. Only counters and timings enter the resource ledger."""
import json
import math
import time
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import BaseModel, ConfigDict, Field


class Budget(BaseModel):
    model_config = ConfigDict(extra="forbid")
    maxRequests: int | None = Field(default=None,ge=0,le=1000,strict=True)
    maxTokens: int | None = Field(default=None,ge=0,le=10000000,strict=True)


class BudgetExceeded(ValueError):
    pass


active = ContextVar("resource_ledger",default=None)


def ledger(budget=None):
    return dict(budget=budget or {},calls=[],cache={},gpuSeconds=0,renderSeconds=0,savedTokensEstimate=0)


def hit(kind):
    if (usage := active.get()) is not None:
        usage["cache"][kind] = usage["cache"].get(kind,0)+1


@contextmanager
def measure(key):
    before = time.monotonic()
    try:
        yield
    finally:
        if (usage := active.get()) is not None:
            usage[key] = round(usage[key]+time.monotonic()-before,3)


def estimate(text):
    return math.ceil(len(text.encode("utf-8"))/3)


def start(provider, prompt, max_output=0, *, before_request=None):
    usage = active.get()
    if usage is None:
        if before_request:
            before_request()
        return None
    budget = usage["budget"]
    calls = usage["calls"]
    if budget.get("maxRequests") is not None and len(calls)>=budget["maxRequests"]:
        raise BudgetExceeded("Wyczerpano limit zapytań do modeli.")
    count = estimate(prompt)
    if budget.get("maxTokens") is not None:
        if any(call["output"] is None for call in calls):
            raise BudgetExceeded("Brak pomiaru odpowiedzi. Nie można potwierdzić pozostałego budżetu.")
        used = sum((call["input"] or 0)+(call["output"] or 0) for call in calls)
        if used+count+max_output>budget["maxTokens"]:
            raise BudgetExceeded("Budżet tokenów nie wystarcza na kolejne zapytanie.")
    if before_request:
        before_request()
    call = dict(provider=provider,input=count,output=None,inputType="estimated",outputType="unavailable")
    calls.append(call)
    return call


def finish(call, text, reported=None):
    if call is None:
        return
    reported = reported if isinstance(reported,dict) else {}
    for key,alias in (("input","prompt_tokens"),("output","completion_tokens")):
        value = reported.get(key+"_tokens",reported.get(alias))
        if type(value) is int and value>=0:
            call[key],call[key+"Type"] = value,"exact"
        elif key=="output" and isinstance(text,str):
            call[key],call[key+"Type"] = estimate(text),"estimated"


def cli_result(provider, output):
    if provider=="claude":
        answer = json.loads(output)
        if answer.get("is_error"):
            raise RuntimeError("Claude zwrócił błąd")
        usage = answer.get("usage")
        if isinstance(usage,dict) and type(usage.get("input_tokens")) is int:
            # Claude separates uncached input, cache creation and cache reads.
            counts = [usage.get(key,0) for key in
                      ("input_tokens","cache_creation_input_tokens","cache_read_input_tokens")]
            if all(type(value) is int and value>=0 for value in counts):
                usage = dict(usage,input_tokens=sum(counts))
        return answer["result"],usage
    text, totals = "", {}
    for line in output.splitlines():
        event = json.loads(line)
        if event.get("type")=="item.completed" and event.get("item",{}).get("type")=="agent_message":
            text = event["item"]["text"]
        if event.get("type")=="turn.completed":
            for key, value in event.get("usage",{}).items():
                if type(value) is int and value>=0:
                    totals[key] = totals.get(key,0)+value
    return text,totals


def cached_plan(target: Path, validate, generate, prompt):
    target.parent.mkdir(parents=True,exist_ok=True)
    if target.is_file() and target.resolve()==target:
        try:
            text = target.read_text(encoding="utf-8")
            result = validate(text)
            hit("planner")
            if (usage := active.get()) is not None:
                usage["savedTokensEstimate"] += estimate(prompt)+estimate(text)
            return result
        except (ValueError,TypeError,KeyError,OSError):
            pass
    text = generate()
    # Keep the paid answer even if it fails validation: a fixed validator can reuse it.
    with TemporaryDirectory(dir=target.parent) as tmp:
        path = Path(tmp)/"answer.json"
        path.write_text(text,encoding="utf-8")
        path.replace(target)
    return validate(text)
