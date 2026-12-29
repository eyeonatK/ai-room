"""디스코드 AI 회의방: Claude Code, Codex, Gemini(Antigravity CLI)

준비: pip install -U discord.py
환경변수: DISCORD_TOKEN(봇 토큰), OWNER_ID(내 사용자 ID), CHANNEL_ID(채널 ID)
          WORKDIR(선택, AI가 읽을 폴더. 기본값 ./workspace)
          WORKER, JUDGE(선택, !작업과 토론 정리를 맡을 AI: claude, codex, gemini. 기본값 claude)
실행: start.bat (같은 폴더의 .env에서 환경변수를 읽는다)
"""
import asyncio
import os
import re
import shutil
import subprocess
from collections import deque
from datetime import datetime
from pathlib import Path

import discord

WORKDIR = Path(os.environ.get("WORKDIR", "workspace")).resolve()
TIMEOUT = 300          # AI 한 번 응답의 최대 대기 시간(초)
HISTORY_CHARS = 10000  # AI에게 넘길 최근 대화 길이

# 토론과 질문은 읽기 전용으로 실행한다. "{prompt}"가 없으면 표준입력으로 전달한다.
AGENTS = {
    "claude": ("Claude", 0xD97757, ["claude", "-p", "--tools", "Read,Glob,Grep"]),
    "codex": ("Codex", 0x10A37F, ["codex", "exec", "--sandbox", "read-only",
                                  "--skip-git-repo-check", "-"]),
    "gemini": ("Gemini", 0x4285F4, ["agy", "-p", "{prompt}", "--sandbox",
                                    "--mode", "plan"]),
}
# !작업 전용: WORKDIR 안의 파일을 만들고 고칠 수 있다. Codex는 명령도 실행할 수 있다.
WORK_CMDS = {
    "claude": ["claude", "-p", "--tools", "Read,Glob,Grep,Edit,Write",
               "--permission-mode", "acceptEdits"],
    "codex": ["codex", "exec", "--sandbox", "workspace-write", "--skip-git-repo-check", "-"],
    "gemini": ["agy", "-p", "{prompt}", "--sandbox", "--mode", "accept-edits"],
}
WORKER = os.environ.get("WORKER", "claude").strip().lower()
JUDGE = os.environ.get("JUDGE", "claude").strip().lower()
if WORKER not in AGENTS or JUDGE not in AGENTS:
    raise SystemExit("WORKER와 JUDGE에는 claude, codex, gemini 중 하나를 쓰세요.")
WORK_TIMEOUT = 1800
HELP = ("`!claude 질문` `!codex 질문` `!gemini 질문` 한 명에게\n"
        "`!all 질문` 모두에게 동시에\n"
        f"`!토론 주제` 독립 의견 → 서로 반박 → {AGENTS[JUDGE][0]} 정리\n"
        f"`!작업 내용` 지금까지의 대화를 바탕으로 {AGENTS[WORKER][0]}가 파일 작업\n"
        "`!멈춤` 진행 중단 · `!새로` 대화 기억 비우기")

history = deque(maxlen=60)
meeting = None  # 현재 회의의 원문 파일. !새로 또는 재시작 뒤 첫 발언에서 새로 만든다.

SECRETS = [v for k, v in os.environ.items()
           if re.search(r"(TOKEN|KEY|SECRET|PASSWORD)$", k, re.I) and len(v) >= 8]
# shortcut: 환경변수 값과 흔한 키 형식(디스코드, OpenAI/Anthropic, Google, GitHub)만 가린다. 다른 서비스를 쓰면 추가한다.
KEY_FORMAT = re.compile(r"\b(?:[\w-]{24,}\.[\w-]{6}\.[\w-]{27,}|sk-[\w-]{20,}|AIza[\w-]{35}"
                        r"|gh[pousr]_\w{36,}|github_pat_\w{50,})")


def hide(text):
    """토큰과 API 키를 가린다."""
    for v in SECRETS:
        text = text.replace(v, "[삭제]")
    return KEY_FORMAT.sub("[삭제]", text)


async def record(channel, who, text):
    """발언을 회의 원문 파일에 바로 덧붙인다. 실패하면 알리기만 하고 계속한다."""
    global meeting
    now = datetime.now()
    if meeting is None:
        meeting = WORKDIR / "회의원문" / f"{now:%Y-%m-%d_%H%M%S}.md"
    try:
        meeting.parent.mkdir(parents=True, exist_ok=True)
        with open(meeting, "a", encoding="utf-8", newline="") as f:
            f.write(f"## {who} ({now:%Y-%m-%d %H:%M:%S})\n\n{hide(text)}\n\n")
    except (OSError, ValueError) as e:
        await channel.send(f"⚠️ 회의 원문 저장 실패: {who} 발언 ({type(e).__name__}). 진행은 계속합니다.")


def recent():
    return "\n\n".join(history)[-HISTORY_CHARS:]


async def ask(key, prompt, cmd=None, timeout=None):
    """CLI를 실행하고 (성공 여부, 답변)을 돌려준다."""
    cmd, timeout = cmd or AGENTS[key][2], timeout or TIMEOUT
    exe = shutil.which(cmd[0])
    if not exe:
        return False, f"`{cmd[0]}` 명령을 찾을 수 없습니다. 설치와 로그인을 확인하세요."
    by_arg = "{prompt}" in cmd
    args = [prompt if a == "{prompt}" else a for a in cmd[1:]]
    # 봇 토큰은 AI 프로세스에 넘기지 않는다.
    env = {k: v for k, v in os.environ.items() if k != "DISCORD_TOKEN"}
    proc = await asyncio.create_subprocess_exec(
        exe, *args, cwd=WORKDIR, env=env,
        stdin=asyncio.subprocess.DEVNULL if by_arg else asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        out, err = await asyncio.wait_for(
            proc.communicate(None if by_arg else prompt.encode()), timeout)
    except asyncio.TimeoutError:
        return False, f"{timeout}초 안에 답하지 않아 중단했습니다."
    finally:
        if proc.returncode is None:
            if os.name == "nt":  # npm용 .cmd는 안쪽 프로그램까지 함께 꺼야 한다.
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
            proc.kill()
            await proc.wait()
    text = out.decode(errors="replace").strip()
    if proc.returncode:
        detail = err.decode(errors="replace").strip() or text
        return False, f"오류(코드 {proc.returncode})\n{detail[-1000:]}"
    return (True, text) if text else (False, "빈 답변입니다. CLI를 최신 버전으로 업데이트해 보세요.")


async def speak(channel, key, prompt, label="", remember=True, **run):
    """답이 준비되는 즉시 디스코드에 올린다."""
    name, color, _ = AGENTS[key]
    ok, text = await ask(key, prompt, **run)
    text = hide(text)
    title = f"{name} · {label}" if label else name
    if ok:
        await record(channel, title, text)
    for i in range(0, len(text), 4000):
        e = discord.Embed(description=text[i:i + 4000], color=color if ok else 0x999999)
        e.set_author(name=title if ok else f"{title} (실패)")
        await channel.send(embed=e, allowed_mentions=discord.AllowedMentions.none())
    if ok and remember:
        history.append(f"[{title}]\n{text}")
    return ok, text


def base(key):
    return (f"당신은 {AGENTS[key][0]}이고 디스코드 회의에 참여 중입니다. 한국어로 핵심만 "
            "800자 이내로 답하세요. 추측은 추측이라고 밝히고 파일은 수정하지 마세요.\n\n")


async def ask_many(channel, keys, question):
    context = recent()
    history.append(f"[사용자]\n{question}")
    await record(channel, "사용자", question)
    await asyncio.gather(*(speak(
        channel, k, f"{base(k)}[이전 대화]\n{context}\n\n[질문]\n{question}") for k in keys))


async def debate(channel, topic):
    context = recent()
    history.append(f"[사용자]\n토론 주제: {topic}")
    await record(channel, "사용자 · 토론 주제", topic)
    head = f"[이전 대화]\n{context}\n\n[주제]\n{topic}\n\n"
    await channel.send("**1단계** 서로의 답을 보지 않고 의견을 냅니다.")
    got = await asyncio.gather(*(speak(
        channel, k, base(k) + head + "당신의 결론, 근거, 가장 큰 위험을 말하세요. "
        "독립 의견이 필요하니 회의원문 폴더는 읽지 마세요.",
        "의견", False) for k in AGENTS))
    first = {k: t for k, (ok, t) in zip(AGENTS, got) if ok}
    if len(first) < 2:
        await channel.send("답한 AI가 2개 미만이라 토론을 멈춥니다.")
        return
    await channel.send("**2단계** 서로의 의견을 반박합니다.")

    def others(me):
        return "\n\n".join(f"[{AGENTS[k][0]}]\n{t}" for k, t in first.items() if k != me)
    got = await asyncio.gather(*(speak(
        channel, k, f"{base(k)}{head}[내 의견]\n{first[k]}\n\n[다른 의견]\n{others(k)}\n\n"
        "다른 의견의 가장 약한 점을 짚고, 내 의견을 바꿀 점이 있으면 바꾸세요.",
        "반박", False) for k in first))
    second = {k: t for k, (ok, t) in zip(first, got) if ok}
    await channel.send("**3단계** 정리합니다.")
    judge = JUDGE if JUDGE in first else next(iter(first))
    log = "\n\n".join(f"[참가자 {i}]\n의견: {first[k]}\n반박: {second.get(k, '없음')}"
                      for i, k in enumerate(first, 1))
    await speak(channel, judge, f"{base(judge)}{head}{log}\n\n다수결이 아니라 근거로 판단해 "
                "합의점, 남은 쟁점, 추천안, 사람이 확인할 것을 정리하세요.", "정리")


async def do_work(channel, task):
    context = recent()
    history.append(f"[사용자]\n작업 요청: {task}")
    await record(channel, "사용자 · 작업 요청", task)
    source = (f"{meeting}\n회의록을 쓸 때는 반드시 이 파일을 끝까지 읽고 그 내용으로 쓰세요. "
              "이 원문 파일은 수정하지 마세요." if meeting.exists() else
              "저장에 실패해 파일이 없습니다. 회의록에 빠진 발언은 빠졌다고 적으세요.")
    await channel.send(f"{AGENTS[WORKER][0]}가 작업을 시작합니다.")
    # Gemini는 터미널 명령을 쓰려다 거부되면 작업을 끝내지 않고 멈춘다.
    note = ("터미널 명령은 거부되니 쓰지 말고 파일 읽기·쓰기 도구만 쓰세요.\n\n"
            if WORKER == "gemini" else "")
    await speak(channel, WORKER, note + "현재 폴더 안에서만 아래 작업을 하세요. 이전 대화의 결론을 "
                "참고하고, 끝나면 바꾼 파일과 사람이 확인할 점을 한국어로 짧게 보고하세요.\n\n"
                f"[현재 회의 원문 파일]\n{source}\n\n"
                f"[이전 대화]\n{context}\n\n[작업]\n{task}", "작업",
                cmd=WORK_CMDS[WORKER], timeout=WORK_TIMEOUT)


class Room(discord.Client):
    def __init__(self, owner, channel_id):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(intents=intents)
        self.owner, self.channel_id, self.job = owner, channel_id, None

    async def on_ready(self):
        print(f"{self.user} 접속 완료. 디스코드에서 !도움 을 입력하세요.")

    async def on_message(self, m):
        global meeting
        # 주인이 지정 채널에 쓴 명령에만 반응한다.
        if m.author.id != self.owner or m.channel.id != self.channel_id:
            return
        if not m.content.startswith("!"):
            if m.content and self.job and not self.job.done():
                await record(m.channel, "사용자", m.content)  # 진행 중에 한 말도 원문에 남긴다.
            return
        cmd, _, text = m.content[1:].partition(" ")
        cmd, text = cmd.strip().lower(), text.strip()
        busy = self.job and not self.job.done()
        if cmd == "멈춤":
            if busy:
                self.job.cancel()
            await m.channel.send("중단했습니다." if busy else "진행 중인 작업이 없습니다.")
        elif cmd not in (*AGENTS, "all", "토론", "작업", "새로") or (cmd != "새로" and not text):
            await m.channel.send(HELP)
        elif busy:
            await m.channel.send("아직 답변 중입니다. 기다리거나 `!멈춤`을 입력하세요.")
        elif cmd == "새로":
            history.clear()
            meeting = None
            await m.channel.send("대화 기억을 비웠습니다.")
        else:
            work = (debate(m.channel, text) if cmd == "토론" else
                    do_work(m.channel, text) if cmd == "작업" else
                    ask_many(m.channel, list(AGENTS) if cmd == "all" else [cmd], text))
            self.job = asyncio.create_task(self.run_job(m.channel, work))

    async def run_job(self, channel, work):
        try:
            async with channel.typing():
                await work
        except Exception as e:
            print("오류:", hide(repr(e)))
            await channel.send(f"봇 오류: {type(e).__name__}. 터미널을 확인하세요.")


if __name__ == "__main__":
    missing = [k for k in ("DISCORD_TOKEN", "OWNER_ID", "CHANNEL_ID") if not os.environ.get(k)]
    if missing:
        raise SystemExit("환경변수가 없습니다: " + ", ".join(missing))
    WORKDIR.mkdir(parents=True, exist_ok=True)
    Room(int(os.environ["OWNER_ID"]), int(os.environ["CHANNEL_ID"])).run(os.environ["DISCORD_TOKEN"])
