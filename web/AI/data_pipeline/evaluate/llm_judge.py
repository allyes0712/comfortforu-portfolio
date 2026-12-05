import pandas as pd
from vllm import LLM, SamplingParams
from transformers import AutoTokenizer
import json
import os
import re
from pathlib import Path

PIPELINE_ROOT = Path(__file__).resolve().parents[1]
AI_ROOT = PIPELINE_ROOT.parent
LEGACY_JUDGE_DIR = AI_ROOT / 'judge'
MODEL_PATH = str(AI_ROOT / "models" / 'gemma3-qat')
INPUT_CSV = LEGACY_JUDGE_DIR / "worry1_judge.csv"
file_name = os.path.splitext(os.path.basename(INPUT_CSV))[0]  

CASE='emotion'         
OUTPUT_CSV = LEGACY_JUDGE_DIR / f"worry1_judge_{CASE}.csv"

EMOTION_GUIDE = '\n[emotion] 아래 단어 중 1~3가지를 선택합니다. 제시되지 않은 단어는 사용하지 마세요.\n- 불안: 나쁜 일이 일어날까봐 두려움  \n- 열등감/비교: 타인과의 비교를 통해 자신이 부족하다고 느끼거나, 타인의 성취를 보고 괴로워하는 마음.\n- 자책: 스스로를 탓함  \n- 무기력: 의욕, 힘이 없음  \n- 수치심: 평가받는 것이 두려움  \n- 분노: 참을 수 없이 화가 나고 폭발할 것 같은 상태\n- 슬픔: 상실, 우울  \n- 외로움: 연결되지 못함  \n- 혼란: 선택/정체성 혼동  \n- 압박감: 책임과 부담  \n- 죄책감: 자신이 피해 줬다고 느낌  \n- 좌절: 의지나 목표가 거부되어 마음이나 기운이 꺾임.\n- 후회: 과거가 아쉬움  \n- 허무: 목적/의미 상실  \n- 억울함: 잘못이 없고 부당하다고 느낌\n- 자만: 자신을 과대평가하고, 우월하다고 생각함.  \n- 권태: 일상/관계가 지루함  \n- 욕심: 더 많이 원함  \n- 집착: 놓지 못함  \n- 게으름: 해야 할 일을 미룸 \n'

SITUATION_GUIDE="""
[situation] 아래 단어 중 1~3가지를 선택합니다. 제시되지 않은 단어는 사용하지 마세요.
일/공부, 진로/성취, 실패/좌절, 연애/사랑, 가족, 친구/지인, 사회/세상, 돈/경제, 건강, 도전/변화, 슬럼프, 번아웃, 상실, 시간/나이, 자아
"""

TYPE_GUIDE='\n[type] 사용자에게 가장 필요한 것을 아래 세부 레이블 중 1개를 선택하세요. 제시되지 않은 단어는 사용하지 마세요.\n- 동기 부여 조언: 행동을 할 에너지를 제공하고 동력을 제공하는 경우.\n- 관점 변화 조언: 고정관념, 생각의 틀, 부정적인 관점을 깨고 새로운 시각을 제공하는 경우.\n- 규범 제시 조언: 구체적인 행동, 규칙을 제공하는 경우.\n- 공감형 위로: 감정의 정당화를 제공하고, 해당 감정을 인정하고 수용하며, 공감, 지지, 연대, 유대감을 제공하는 경우.\n- 희망형 위로: 미래에 희망이 존재한다는 가능성을 제공하는 경우.\n- 심리적 안도 위로: 강박이나, 책임감과 같은 현재 감정의 무게를 덜어주는 경우.\n'

print('🚀 vLLM 엔진 시동 거는 중...')
llm = LLM(
    model=MODEL_PATH,
    quantization="compressed-tensors", 
    dtype='auto',            
    gpu_memory_utilization=0.92,  
    max_model_len=1536,           
    tensor_parallel_size=1,
    trust_remote_code=True  
)

tokenizer = AutoTokenizer.from_pretrained(MODEL_PATH)


df = pd.read_csv(INPUT_CSV)

print(f"📊 총 {len(df)}개의 데이터 평가를 준비합니다.")


def worry_emotion_judge(row):
    # CSV의 각 컬럼 내용을 가져옴
    user_q = row['worry']
    ans_a = row['emotion_q2']
    ans_b = row['emotion_q2i']
    ans_c = row['emotion_q3']
    ans_d = row['emotion_q3i']

    # Gemma에게 보여줄 내용 구성
    judge_content = f"""
### 역할
당신은 AI 모델의 심리상담 능력을 평가하는 [수석 심리상담가]입니다.
각 모델들이 사용자의 고민 상황 속의 감정을 적절히 분석하였는지 평가합니다.
AI 모델들은 아래 제공된 **[감정 가이드라인]**에 있는 단어만 사용하여 분석해야 합니다.

### [감정 가이드라인] (참고 기준표)
{EMOTION_GUIDE}

### 사용자 고민
"{user_q}"

### 모델들의 답변 후보
[모델 A]: {ans_a}
[모델 B]: {ans_b}
[모델 C]: {ans_c}
[모델 D]: {ans_d}

### 채점 기준 (Strict Rubric)
1. **정확성 (50점)**: 사용자의 핵심 감정을 정확히 포착했는가?
2. **규칙 준수 (10점)**: 가이드라인에 없는 단어를 쓰면 가차 없이 **0점 처리**하거나 대폭 감점하세요.
3. **정밀성 (40점)**: 불필요한 단어(False Positive)를 넣지 않았는가? (예: '불안'만 있으면 되는데 '압박감'을 굳이 넣어서 틀렸다면 감점)

### 출력 형식 (JSON)
{{
    "score_a": 85,
    "score_b": 92,
    "score_c": 70,
    "score_d": 65,
    "reason": "점수 도출 이유 (짧고 명확하게. 예: 모델 A는 가이드라인에 없는 '질투'라는 단어를 써서 감점됨)"
}}
"""
    return judge_content

batch_prompts = []
for idx, row in df.iterrows():
    user_content = worry_emotion_judge(row)
    
    messages = [{"role": "user", "content": user_content}]
    full_prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    batch_prompts.append(full_prompt)

# 2. 추론 실행
print('⚡ 채점 시작 (Scoring Mode)...')
sampling_params = SamplingParams(temperature=0.1, max_tokens=1024)
outputs = llm.generate(batch_prompts, sampling_params)

# 3. 결과 파싱 (점수용)
score_a_list = []
score_b_list = []
score_c_list = []
score_d_list = []
reason_list = []

def clean_json_text(text):
    text = re.sub(r"```json\s*", '', text)
    text = re.sub('```', '', text)
    return text.strip()

for output in outputs:
    generated_text = output.outputs[0].text
    try:
        cleaned_text = clean_json_text(generated_text)
        data = json.loads(cleaned_text)
        
        # 점수 가져오기 (없으면 0점 처리)
        score_a_list.append(data.get("score_a", 0))
        score_b_list.append(data.get("score_b", 0))
        score_c_list.append(data.get("score_c", 0))
        score_d_list.append(data.get("score_d", 0))
        reason_list.append(data.get("reason", "N/A"))
        
    except json.JSONDecodeError:
        score_a_list.append(-1) # 에러나면 -1
        score_b_list.append(-1)
        score_c_list.append(-1)
        score_d_list.append(-1)
        reason_list.append("Parsing Failed")

# 4. 저장
df['score_q2'] = score_a_list
df['score_q2i'] = score_b_list
df['score_q3'] = score_c_list
df['score_q3i'] = score_d_list
df['reason'] = reason_list

# 원하는 컬럼만 저장
target_columns = [
    'worry', 
    'score_q2', 'score_q2i', 'score_q3', 'score_q3i', # 점수 컬럼
    'reason',
    'emotion_q2', 'emotion_q2i', 'emotion_q3', 'emotion_q3i' # 원본 답변도 뒤에 붙여두기
]

final_df = df[target_columns]
final_df.to_csv(OUTPUT_CSV, index=False, encoding='utf-8-sig')

print('✅ 점수 평가 완료! 파일 저장됨.')
