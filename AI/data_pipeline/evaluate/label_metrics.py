import pandas as pd
import json
import ast
import numpy as np
from pathlib import Path

# 저장된 파일 경로
PIPELINE_ROOT = Path(__file__).resolve().parents[1]
AI_ROOT = PIPELINE_ROOT.parent
LEGACY_TEST_DIR = AI_ROOT / "test"
INPUT_FILE = LEGACY_TEST_DIR / "1.csv"
save_path = LEGACY_TEST_DIR / "1_result.csv"
def robust_parse_to_set(x):
    if isinstance(x, pd.Series):
        x = x.iloc[0]

    if pd.isna(x):
        return set()
    
    x = str(x).strip()
    
    # 1. 이미 리스트인 경우
    if isinstance(x, list):
        return set(x)

    # 2. JSON 파싱 시도 (쌍따옴표)
    try:
        return set(json.loads(x))
    except:
        pass

    # 3. ast.literal_eval 시도 (홑따옴표가 있는 Python 리스트 형태 ['A', 'B'])
    try:
        parsed = ast.literal_eval(x)
        if isinstance(parsed, list):
            return set(parsed)
    except:
        pass

    # 4. 대괄호로 감싸져 있는데 파싱 실패한 경우 (강제 파싱)
    if x.startswith('[') and x.endswith(']'):
        try:
            content = x[1:-1] # 대괄호 제거
            # 쉼표로 나누고 따옴표 제거
            items = [item.strip().strip('"').strip("'") for item in content.split(',')]
            return set(item for item in items if item) # 빈 문자열 제외
        except:
            pass
            
    # 5. 위의 모두 해당 안 되면 그냥 단일 문자열로 취급 (예: PERFECTIONISM)
    # 단, 빈 문자열이면 빈 집합 반환
    if not x:
        return set()
        
    return {x}

def calculate_metrics(true_set, pred_set):
    # 둘 다 비어있으면(None vs None) 정답으로 간주
    if not true_set and not pred_set:
        return 1.0, 1.0, 1.0, 1.0
    
    intersection = len(true_set & pred_set) # 교집합
    union = len(true_set | pred_set)        # 합집합
    
    # Jaccard
    jaccard = intersection / union if union > 0 else 0.0

    # Precision (모델 예측 중 정답 비율)
    precision = intersection / len(pred_set) if len(pred_set) > 0 else 0.0

    # Recall (실제 정답 중 맞춘 비율)
    recall = intersection / len(true_set) if len(true_set) > 0 else 0.0

    # F1 Score
    if (precision + recall) > 0:
        f1 = 2 * (precision * recall) / (precision + recall)
    else:
        f1 = 0.0

    return precision, recall, f1, jaccard


def evaluate_models():
    # 데이터 로드
    df = pd.read_csv(INPUT_FILE)

    TARGET_COLS = ["emotion", "situation", "tendency", "solution"]

    print(f"📂 데이터 로드 완료: 총 {len(df)}행")
    print(f"🎯 평가 대상 컬럼: {TARGET_COLS}")

    df_answer = df[df['model_name'] == 'answer'].set_index('worry')
    df_models = df[df['model_name'] != 'answer']


    if df_answer.empty:
        print("❌ 'answer' 데이터가 없습니다. 먼저 정답 데이터를 생성하세요.")
        return

    results = []

    # 모델별 루프
    model_list = df_models['model_name'].unique()
    
    for model_name in model_list:
        print(f"\n📊 [{model_name}] 평가 중...")
        current_model_df = df_models[df_models['model_name'] == model_name]
        
        # 모델별 점수 담을 통
        scores = {col: {'prec': [], 'rec': [], 'f1': [], 'jac': []} for col in TARGET_COLS}

        for _, row in current_model_df.iterrows():
            worry_key = row['worry']
            
            # 정답지에 해당 worry가 있는지 확인 (없으면 건너뜀)
            if worry_key not in df_answer.index:
                continue
                
            answer_row = df_answer.loc[worry_key]

            # 타겟 컬럼별 점수 계산
            for col in TARGET_COLS:
                # 파싱 (문자열 -> 집합)
                true_set = robust_parse_to_set(answer_row[col])
                pred_set = robust_parse_to_set(row[col])
                
                p, r, f, j = calculate_metrics(true_set, pred_set)
                
                scores[col]['prec'].append(p)
                scores[col]['rec'].append(r)
                scores[col]['f1'].append(f)
                scores[col]['jac'].append(j)

        # 모델별 평균 점수 집계
        for col in TARGET_COLS:
            if not scores[col]['f1']: # 데이터가 하나도 없는 경우 방지
                continue
                
            res_row = {
                "Model": model_name,
                'Column': col,
                "Precision": np.mean(scores[col]['prec']),
                "Recall": np.mean(scores[col]['rec']),
                'F1-Score': np.mean(scores[col]['f1']),
                "Jaccard": np.mean(scores[col]['jac'])
            }
            results.append(res_row)

    # ---------------------------------------------------------
    # 4. 결과 출력 및 저장
    # ---------------------------------------------------------
    if not results:
        print('❌ 평가 결과가 없습니다. 매칭되는 worry 데이터가 없는지 확인하세요.')
        return

    result_df = pd.DataFrame(results)
    
    # 보기 좋게 F1 점수 기준으로 정렬
    result_df = result_df.sort_values(by=['Column', 'F1-Score'], ascending=[True, False])

    print('\n🏆 [최종 평가 결과 (상위 20개 행)]')
    print(result_df.round(3).head(20)) # 상위 20개만 출력

    # CSV 저장
    result_df.to_csv(save_path, index=False, encoding="utf-8-sig")
    print(f"\n💾 전체 평가 결과 저장 완료: {save_path}")

# 실행
if __name__ == '__main__':
    evaluate_models()
