"""Rehearse a dd64397 -> current -> dd64397 upgrade using disposable profiles.

Use --baseline to point to an unmodified dd64397 desktop source directory.
The test never takes a profile path. Each backend is imported in a new process.
"""
import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

BASE = "dd6439783a072fb0565e9b7f21bf48aaea07ad65"
NOW = datetime(2027, 1, 4, 17, 0)
HERE = Path(__file__).resolve().parent


def require(test, reason):
    if not test:
        raise AssertionError(reason)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def files(folder):
    return {p.relative_to(folder).as_posix(): digest(p)
            for p in sorted(folder.rglob("*")) if p.is_file()}


def worker(stage):
    """Invoked only from the disposable parent directory made by main()."""
    from pptx import Presentation
    from app import Studio
    from school import School

    profile = Path.cwd() / {"seed": "source", "restore": "restored"}.get(stage, "upgraded")
    studio = Studio(profile, False)
    library = studio._library
    school = School(library)

    def call(op="get", **fields):
        return school.call(op, fields, NOW)

    def enroll(title, topic, exam):
        ppt = Presentation()
        for heading, body in ((topic, "请先写出判断依据，再独立作答。"), ("课堂笔记", "回到上一题，尝试解释自己的方法。")):
            slide = ppt.slides.add_slide(ppt.slide_layouts[1])
            slide.shapes.title.text = heading
            slide.placeholders[1].text = body
        raw = io.BytesIO()
        ppt.save(raw)
        library.chunk(base64.b64encode(raw.getvalue()), True)
        item = library.ingest(title + ".pptx", dict(goal="points", start=NOW.date().isoformat(), minutes=30))
        key = call("enroll", name=title, ids=[item["id"]])["selected"]
        call("course", k=key, exam=exam, due="", scope=topic)
        return key

    if stage == "seed":
        a = enroll("统计", "条件概率", "2027-01-08T08:00")
        b = enroll("计量", "皮尔逊相关系数", "2027-01-09T09:00")
        call("profile", k=a, style="先说明已知条件")
        # Ensure no active review is scheduled in the confirmed timetable.
        agreed = call("draft", today=60)["proposal"]
        call("approve", id=agreed["id"])
        quiz = call("quiz", k=a)["rooms"][a]["quiz"]
        require(quiz["topic"] == "conditional", "fixture no longer produces conditional probability")
        call("answer", k=a, id=quiz["id"], typed="1/2")
        other = call("quiz", k=b)["rooms"][b]["quiz"]
        call("answer", k=b, id=other["id"], choice=1)
        waiting = call("quiz", k=b)["rooms"][b]["quiz"]
        require(waiting["kind"] == "transfer" and waiting["topic"] == "correlation", "invalid graph fixture")
        call("defer", k=b, id=waiting["id"])
        call("draft", today=45)
    state = call()
    a, b = [next(k for k, c in state["rooms"].items() if c["name"] == name) for name in ("统计", "计量")]
    if stage == "continue":
        old_id = json.loads((Path.cwd() / "old-id.json").read_text(encoding="utf-8"))
        try:
            call("approve", id=old_id)
        except ValueError as exc:
            require("失效" in str(exc), "unexpected approval failure")
        else:
            raise AssertionError("a stale draft should not be approvable")
        # The old spec-only item must now support checking conflicting arithmetic.
        ask = call("chat", k=a, text="我用的是17/32")["rooms"][a]
        require(ask["quiz"]["clarifying"], "missing clarification on upgraded item")
        require("1/2" in ask["quiz"]["prompt"] and "17/32" in ask["quiz"]["prompt"], "wrong values")
        call("chat", k=a, text="分母选错了")
        call("chat", k=a, text="17")
        call("chat", k=a, text="3")
        after = call("chat", k=a, text="3/17")["rooms"][a]
        require(after["proof"][-1]["status"] == "辅助完成", "lost assisted status")
        require(after["skills"][0]["level"] == 2 and not after["quiz"], "premature promotion")
        require(after["skills"][0]["due"] == "01-05 00:00", "expected next-day review")
        deferred = state["rooms"][b]["pending"][0]
        restored = call("resume", k=b, id=deferred["id"])["rooms"][b]["quiz"]
        require(all(restored[key] == deferred[key] for key in ("id", "q")), "deferred quiz changed")
        # On this legacy seed, B was the first two answers. Merely repeating B
        # after an upgrade must not bypass the new reasoning check.
        require(restored["needsReason"], "legacy transfer item bypasses reasoning")
        selected = call("answer", k=b, id=deferred["id"], choice=1)["rooms"][b]
        require(selected["quiz"] and selected["quiz"]["awaitingReason"], "choice alone was accepted")
        require(selected["skills"][0]["level"] == 3, "promotion before reasoning")
        explained = call("chat", k=b, text="这组点接近一条斜直线，适合用直线拟合。")["rooms"][b]
        require(explained["skills"][0]["level"] == 4 and not explained["quiz"], "failed to check evidence")
        call("scratch", k=a, revision=0, text="下次先核对分母")
        state = call("draft", today=35)
    result = dict(rooms=state["rooms"], plan=state["plan"], version=state["version"],
                  proposal=state["proposal"], history=state["history"], docs=state["docs"],
                  pages={doc: school.pages(doc) for doc in state["docs"]},
                  stats=a, opt=b)
    print(json.dumps(result, ensure_ascii=False))


def run(source, folder, stage):
    env = {k: v for k, v in os.environ.items()
           if k.upper() not in ("DEEPSEEK_API_KEY", "DSKEY", "DASHSCOPE_API_KEY", "MINERU_API_KEY")}
    env["LOCALAPPDATA"] = str(folder / "sandbox")
    invoke = ("import sys,runpy; sys.path.insert(0,sys.argv[1]); "
              "runpy.run_path(sys.argv[2])['worker'](sys.argv[3])")
    data = subprocess.check_output(
        [sys.executable, "-I", "-B", "-X", "utf8", "-c", invoke, str(source), str(Path(__file__).resolve()), stage],
        cwd=folder, env=env, timeout=90)
    return json.loads(data.decode("utf-8"))


def compare(old, upgraded):
    for key in ("plan", "version", "history", "docs", "pages", "stats", "opt"):
        require(old[key] == upgraded[key], "changed " + key)
    for room in (old["stats"], old["opt"]):
        before, after = old["rooms"][room], upgraded["rooms"][room]
        for field in ("name", "exam", "ids", "profile", "proof", "messages", "pending"):
            require(before[field] == after[field], "changed " + field)
    a = old["stats"]
    for field in ("q", "id", "stage", "concept", "topic"):
        require(old["rooms"][a]["quiz"][field] == upgraded["rooms"][a]["quiz"][field],
                "current question changed " + field)
    require(upgraded["proposal"] is None, "old unverified draft should be invalidated")
    message = upgraded["rooms"]["home"]["messages"][-1]["text"]
    require("作废" in message or "失效" in message, "missing explicit invalidation notice")
    return message


def rehearse(source, folder):
    original, snapshot, candidate, restore = (folder / name for name in ("source", "snapshot", "upgraded", "restored"))
    old = run(source, folder, "seed")
    require(old["version"] == 1 and old["plan"] and old["proposal"]["today"] == 45, "incomplete seed")
    require(old["rooms"][old["opt"]]["pending"], "deferred item missing")
    require(len(old["docs"]) == 2 and all(len(v) == 2 for v in old["pages"].values()), "missing pages")
    # The child process has exited. SQLite and all associated files are closed.
    shutil.copytree(original, snapshot)
    hashes = files(original)
    require(hashes == files(snapshot), "snapshot mismatch")
    shutil.copytree(snapshot, candidate)
    first = run(HERE, folder, "first")
    notice = compare(old, first)
    second = run(HERE, folder, "second")
    require(first == second, "non-idempotent startup")
    (folder / "old-id.json").write_text(json.dumps(old["proposal"]["id"]), encoding="utf-8")
    changed = run(HERE, folder, "continue")
    require(changed["plan"] == old["plan"] and changed["version"] == 1, "changed confirmed tasks")
    require(changed["proposal"]["today"] == 35, "new proposal missing")
    reboot = run(HERE, folder, "reboot")
    require(reboot == changed, "current state not preserved on cold start")
    require(reboot["rooms"][old["stats"]]["draft"] == "下次先核对分母", "scratch lost")
    require(not reboot["rooms"][old["opt"]].get("draft"), "cross-subject data leakage")
    shutil.copytree(snapshot, restore)
    require(hashes == files(restore), "restored bytes differ before old boot")
    restored = run(source, folder, "restore")
    require(old == restored, "old service cannot reproduce the original state")
    require(files(original) == hashes == files(snapshot), "upgrade touched backup or source")
    return dict(originalSHA256=hashes, upgradedSHA256=files(candidate),
                materials=len(old["docs"]), courses=len(old["rooms"])-1,
                confirmedTasks=len(old["plan"]), confirmedVersion=old["version"],
                priorAttemptCount=sum(len(c["proof"]) for c in old["rooms"].values()),
                originalPendingMinutes=old["proposal"]["today"], oldProposalNotice=notice,
                migratedQuestionId=old["rooms"][old["stats"]]["quiz"]["id"],
                migratedStatus=changed["rooms"][old["stats"]]["proof"][-1]["status"],
                migratedReviewDue=changed["rooms"][old["stats"]]["skills"][0]["due"],
                deferredQuestionResumed=True, oldApprovalRejected=True, idempotentStartup=True,
                graphTransferLevels=[old["rooms"][old["opt"]]["skills"][0]["level"], 3,
                                     changed["rooms"][old["opt"]]["skills"][0]["level"]],
                confirmedPlanPreserved=True, newPendingMinutes=reboot["proposal"]["today"],
                reopenedWithSeparateDraft=True, originalAndSnapshotIntact=True,
                restoredOriginalStateExactly=True, restoredPendingMinutes=restored["proposal"]["today"])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline", required=True, type=Path, help="dd64397 checkout, desktop subdirectory")
    p.add_argument("--out", required=True, type=Path, help="fresh report directory")
    args = p.parse_args()
    source = args.baseline.resolve()
    require((source / "school.py").is_file() and source != HERE, "baseline must be a separate desktop directory")
    rev = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    require(rev == BASE, "wrong baseline revision")
    changes = subprocess.check_output(["git", "-C", str(source), "status", "--porcelain", "--", "*.py"])
    require(not changes, "baseline Python sources changed")
    args.out.mkdir(parents=True, exist_ok=False)
    report = dict(source=BASE, simulatedNow=NOW.isoformat(), ranAt=datetime.now(timezone.utc).isoformat(),
                  mode="Synthetic material, isolated profile, offline desktop services, simulated time",
                  candidateFiles={f.name:digest(f) for f in HERE.glob("*.py") if not f.name.startswith("test_")})
    with tempfile.TemporaryDirectory(prefix="mentor-upgrade-") as tmp:
        report.update(rehearse(source, Path(tmp)))
    report["passed"] = True
    (args.out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(report["confirmedTasks"], "tasks, old draft", report["originalPendingMinutes"],
          "new draft", report["newPendingMinutes"], "restored", report["restoredPendingMinutes"], "PASS")


if __name__ == "__main__":
    main()
