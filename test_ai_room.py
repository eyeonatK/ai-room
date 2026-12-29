"""회의 원문 저장과 중단 테스트. AI와 디스코드는 가짜로 대신한다. 실행: python test_ai_room.py"""
import asyncio
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ai_room

real_ask = ai_room.ask
SECRET = "fake-secret-value"
LONG = "긴 의견\r\n" + "가" * 9000 + "끝"


class Channel:
    def __init__(self):
        self.sent = []

    async def send(self, text=None, embed=None, **_):
        self.sent.append(text or embed.description)


class RecordTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir, self.prompts, self.channel = Path(tmp.name), [], Channel()
        for name, value in (("WORKDIR", self.dir), ("meeting", None), ("SECRETS", [SECRET]),
                            ("WORKER", "claude"), ("JUDGE", "claude"),
                            ("ask", self.fake_ask)):
            p = patch.object(ai_room, name, value)
            p.start()
            self.addCleanup(p.stop)
        ai_room.history.clear()

    async def fake_ask(self, key, prompt, **run):
        self.last = key, run.get("cmd")
        self.prompts.append(prompt)
        if "약한 점" in prompt:
            # 반박을 시작할 때 의견은 이미 파일에 있어야 한다.
            self.seen = ai_room.meeting.exists() and ai_room.meeting.read_bytes().decode()
            return True, f"{key} 반박 {SECRET}"
        return True, f"{key} 정리" if "다수결" in prompt else f"{key} {LONG}"

    async def test_debate_saved_and_path_passed(self):
        await ai_room.debate(self.channel, "주제 원문")
        files = list((self.dir / "회의원문").glob("*.md"))
        self.assertEqual(len(files), 1)
        text = files[0].read_bytes().decode("utf-8")
        for key, (name, *_) in ai_room.AGENTS.items():
            self.assertIn(f"{key} {LONG}", self.seen)
            self.assertRegex(text, rf"## {name} · 의견 \(\d{{4}}-\d\d-\d\d \d\d:\d\d:\d\d\)")
            self.assertIn(f"{key} 반박 [삭제]", text)
        self.assertIn("주제 원문", text)
        self.assertIn("claude 정리", text)
        self.assertNotIn(SECRET, text + "".join(self.channel.sent))

        await ai_room.do_work(self.channel, "회의록 작성")
        self.assertIn(str(files[0]), self.prompts[-1])

    async def test_worker_and_judge_can_change(self):
        with patch.object(ai_room, "WORKER", "codex"), patch.object(ai_room, "JUDGE", "gemini"):
            await ai_room.debate(self.channel, "주제")
            self.assertIn("gemini 정리", self.channel.sent)
            await ai_room.do_work(self.channel, "작업")
        self.assertEqual(self.last, ("codex", ai_room.WORK_CMDS["codex"]))

    async def test_debate_continues_when_save_fails(self):
        (self.dir / "회의원문").write_text("폴더를 만들 수 없게 막는 파일")
        await ai_room.debate(self.channel, "주제")
        self.assertIn("claude 정리", self.channel.sent)
        self.assertTrue(any("저장 실패" in t for t in self.channel.sent))

    @unittest.skipUnless(os.name == "nt", "윈도우의 .cmd 실행 전용")
    async def test_stop_kills_program_inside_cmd(self):
        beat = self.dir / "beat.txt"
        (self.dir / "child.py").write_text(
            "import time\nfor _ in range(100):\n"
            "    open('beat.txt', 'a').write('x')\n    time.sleep(0.1)\n")
        fake = self.dir / "fake.cmd"
        fake.write_text(f'@"{sys.executable}" child.py\n')
        job = asyncio.create_task(real_ask("codex", "질문", cmd=[str(fake)]))
        for _ in range(100):
            if beat.exists():
                break
            await asyncio.sleep(0.1)
        self.assertTrue(beat.exists())
        job.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await job
        size = beat.stat().st_size
        await asyncio.sleep(1)
        self.assertEqual(beat.stat().st_size, size)


if __name__ == "__main__":
    unittest.main()
