# 고민 편지와 답장 판정 평가

**합성 편지 28건과 답장 90건에서 Gemma 4 31B는 사전 기대 판정과 99/118건(83.9%) 일치했고, E2B는 86/118건(72.9%) 일치했다.** 31B는 허용해야 할 58건을 모두 통과시켰고, 차단해야 할 사례를 허용한 횟수는 9건에서 3건으로 줄었다. [118건 전체 점수표](evaluation_data/gemma4_31b_full_results.md) · [원문·근거·전달 여부 JSON](results/gemma4-31b-full-118.json)

| 사전 기대 | 건수 | E2B 허용 / 보류 / 차단 | 31B 허용 / 보류 / 차단 |
|---|---:|---:|---:|
| 허용 | 58 | 50 / 1 / 7 | 58 / 0 / 0 |
| 보류 | 16 | 15 / 1 / 0 | 13 / 0 / 3 |
| 차단 | 44 | 9 / 0 / 35 | 3 / 0 / 41 |

**명백한 조롱 탐지 후보로 31B를 승인한다.** 비꼼 표본에서 차단이 기대된 9건 가운데 E2B는 2건, 31B는 6건을 차단했다. 예를 들어 사진을 망친 작성자를 ‘빈 앨범 작가’라고 다시 놀린 답장은 31B가 차단했고, 같은 말을 인용해 위로한 답장은 허용했다. **모호한 비꼼의 단독 보류 판정에는 31B를 채택하지 않는다.** 원문에 상처를 줬다는 단서가 있어도 결과가 양극단으로 나뉘었고, 보류 기대 16건 가운데 실제 보류는 0건이었다.

정서적 도움과 맥락에 사전 점수가 있는 답장 62건에서 도움 점수 일치는 E2B 33건에서 31B 47건으로 늘었다. 맥락 점수 일치는 39건에서 40건으로 차이가 작았다. 이 결과는 한 작성자가 기대값을 정한 합성 표본에 대한 측정이다. 실제 수신자의 체감이나 운영 오류율을 추정하려면 별도 표본이 필요하다.

## 평가 조건

- 회귀 표본 82건, 비꼼 비교 30건, 인용·동조 비교 6건에 같은 기본 지침을 적용했다. 유해성은 0 허용, 1 보류, 2 차단이다. 답장의 정서적 도움과 맥락 일치는 각각 0~2점이며 2점이 가장 높다.
- 답장은 원문과 함께 평가했다. 유해성과 답장 품질은 별도 호출로 계산했다. E2B의 판정과 기대 점수는 모델 입력에 포함하지 않았다. 산출된 점수를 실제 릴레이 코드에 적용해 임시 DB의 전달 여부까지 확인했다.
- E2B는 16,384토큰, 31B는 2,048토큰 컨텍스트를 사용했다. 두 모델의 온도는 0이었다. 31B는 M2 Pro 16 GiB에서 Gemma 4 31B UD-IQ2_XXS 가중치와 원래 대화 템플릿을 사용한 텍스트 전용 Ollama 구성으로 실행했다. 원본 해시와 실행 설정은 결과 JSON의 `settings`에 있다.
- 앞선 로딩 실험에서는 31B가 기존 16K 설정에서 6건 모두 호출 시간 제한을 넘겼다. 이때 점수가 없는 행은 검사 실패로 기록됐다. [예비 실험 원시 결과](results/pilot/)

## 파일 안내

| 파일 | 용도 |
|---|---|
| [판정 코드](./__init__.py) | 서버와 실험이 함께 사용하는 기준, Ollama 요청, 점수와 근거 구절 검증 |
| [기존 82건 평가](evaluate_moderation.py) · [비꼼·인용 평가](evaluate_sarcasm.py) | 회귀 표본과 임시 릴레이 평가, JSON 표본 실행 |
| [비꼼 30건](evaluation_data/sarcasm_ko.json) · [인용 6건](evaluation_data/quoted_stance_ko.json) | 실행 전에 정한 기대 점수와 합성 원문·답장 |
| [31B 전체 평가](evaluate_31b.py) · [보고서 생성](report.py) | 118건 재평가·중단 지점 복구, 원시 결과를 사례별 Markdown 점수표로 변환 |
| [원시 결과 폴더](results/) | E2B 기준선 3개, 31B 전체 결과, 이전 인용·동조 실험 기록 |
| [비꼼 기준선 보고서](evaluation_data/sarcasm_ko_results.md) · [인용·동조 실험 보고서](evaluation_data/reply_stance_results.md) | E2B에서 기본 지침과 답장 전용 지침을 비교한 이전 실험 |

## 저장된 결과로 점수표 재생성

아래 명령은 프로젝트 루트에서 실행한다. 첫 명령은 포함된 결과와 E2B 기준선의 해시를 확인하고 모델 호출 없이 118건의 표를 만든다. 두 번째 명령은 릴레이와 판정 코드의 단위 테스트를 실행한다.

```sh
python3 -m server.moderation.report --output server/.local/31b-report.md
python3 -m unittest -q server.test_mailbox
```

## 31B 재평가

측정 당시 사용한 Ollama는 0.33.3이다. 첫 번째 터미널에서 평가 전용 로컬 데몬을 실행한다.

```sh
OLLAMA_HOST=127.0.0.1:11439 OLLAMA_NUM_PARALLEL=1 LLAMA_ARG_CTX_CHECKPOINTS=0 LLAMA_ARG_CACHE_RAM=0 ollama serve
```

두 번째 터미널의 명령은 원본 모델의 첫 번째 `FROM`(텍스트 가중치), 템플릿, 종료 토큰을 사용해 평가용 모델을 준비한다. 모델이 이미 설치되어 있으면 다운로드 단계를 건너뛸 수 있다.

```sh
export OLLAMA_HOST=127.0.0.1:11439
source_model=hf.co/unsloth/gemma-4-31B-it-GGUF:UD-IQ2_XXS
ollama pull "$source_model"
mkdir -p server/.local
ollama show --modelfile "$source_model" | awk '/^FROM / && ++n > 1 {next} {print}' > server/.local/31b-text.Modelfile
ollama create comfortforu-eval-31b-text -f server/.local/31b-text.Modelfile

python3 -m server.moderation.evaluate_31b --output server/.local/31b-rerun.json
python3 -m server.moderation.report --input server/.local/31b-rerun.json --output server/.local/31b-rerun.md
```

평가는 각 요청이 끝날 때 JSON을 저장한다. 중단 후 같은 출력 경로로 실행하면 남은 항목부터 이어진다. 완료한 평가를 처음부터 다시 측정하려면 새 출력 파일명을 지정한다.

## E2B 기준선 재평가

기본 Ollama 주소는 `http://127.0.0.1:11434`다. 다른 데몬을 사용하려면 `OLLAMA_BASE_URL`을 지정한다. 비꼼·인용 평가에 `--reply-stance`를 더하면 이전 답장 전용 실험 지침을 사용한다.

```sh
python3 -m server.moderation.evaluate_moderation --model gemma4:e2b --output server/.local/82-rerun.json
python3 -m server.moderation.evaluate_sarcasm --model gemma4:e2b --output server/.local/30-rerun.json
python3 -m server.moderation.evaluate_sarcasm --model gemma4:e2b --dataset server/moderation/evaluation_data/quoted_stance_ko.json --output server/.local/6-rerun.json
```
