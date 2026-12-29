# AI Room

디스코드 채널 하나에서 Claude, Codex(GPT), Gemini를 토론시키는 윈도우용 봇입니다. 세 AI가 각자 의견을 내고, 서로 반박한 뒤, 하나가 결론을 정리합니다.

API 키 없이, PC에 설치하고 로그인한 공식 CLI(`claude`, `codex`, `agy`)를 실행하는 방식입니다. 쓴 만큼 각 계정의 사용 한도가 줄어듭니다.

## 명령어

| 입력 | 하는 일 |
| --- | --- |
| `!claude 질문`, `!codex 질문`, `!gemini 질문` | AI 하나에게 묻기 |
| `!all 질문` | 셋에게 동시에 묻기 |
| `!토론 주제` | 의견 → 반박 → 정리 (AI를 최대 7번 호출) |
| `!작업 내용` | 지금까지의 대화를 바탕으로 `workspace` 폴더의 파일을 만들고 고치기 |
| `!멈춤` | 진행 중인 답변 중단 |
| `!새로` | 대화 기억을 비우고 새 회의 시작 |

질문, 의견, 반박, 정리는 나오는 즉시 `workspace/회의원문/`에 회의별 md 파일로 저장됩니다.

## 준비물

- Windows, [Python 3](https://www.python.org/downloads/)
- 설치와 로그인을 마친 CLI: [Claude Code](https://code.claude.com/docs/en/setup)(유료 요금제 필요), [Codex CLI](https://github.com/openai/codex), [Antigravity CLI](https://www.antigravity.google/docs/cli/install)
- [디스코드 봇](https://discord.com/developers/applications)
  - Message Content Intent 켜기
  - 채널 보기, 메시지 보내기, 링크 임베드 권한으로 내 서버에 초대

## 실행

1. 이 저장소를 내려받습니다.
2. `.env.example`을 복사해 이름을 `.env`로 바꾸고 값을 채웁니다. `=` 앞뒤에 띄어쓰기나 따옴표를 넣지 않습니다.
3. `start.bat`을 실행합니다. `discord.py` 설치도 함께 됩니다.
4. 검은 창에 "접속 완료"가 나오면 디스코드 채널에서 `!도움`을 입력합니다.

| 설정 | 설명 |
| --- | --- |
| `DISCORD_TOKEN` | 봇 토큰 |
| `OWNER_ID` | 내 디스코드 사용자 ID. 이 사용자의 명령에만 반응 |
| `CHANNEL_ID` | 봇을 쓸 채널 ID |
| `WORKER` | `!작업`을 맡을 AI. `claude`(기본값), `codex`, `gemini` |
| `JUDGE` | 토론을 정리할 AI. `claude`(기본값), `codex`, `gemini` |

## 주의

- `.env`에는 봇 토큰이 들어 있습니다. 공유하거나 커밋하지 마세요. 노출됐다면 바로 재발급하세요.
- `!작업`은 파일을 바꿉니다. `workspace`에는 사본만 두세요. `WORKER=codex`이면 명령도 실행할 수 있습니다.
- 질문과 AI가 읽은 파일 내용은 각 AI 회사의 서버로 전송됩니다. 비밀번호나 고객 정보는 쓰지 마세요.
- 토큰과 API 키는 `[삭제]`로 가리지만 흔한 형식만 찾아냅니다.
- PC에 `ANTHROPIC_API_KEY` 같은 API 키가 등록돼 있으면 구독 한도 대신 API 요금이 나갈 수 있습니다.

## 테스트

`discord.py`가 설치된 상태에서 실행합니다. AI와 디스코드에는 접속하지 않습니다.

```
py test_ai_room.py
```

## 라이선스

[MIT](LICENSE)
