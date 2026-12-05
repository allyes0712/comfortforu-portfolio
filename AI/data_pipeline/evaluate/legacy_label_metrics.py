import pandas as pd
import ast
from sklearn.metrics import multilabel_confusion_matrix, accuracy_score, f1_score
import seaborn as sns
import matplotlib.pyplot as plt

df = pd.read_csv("your_file.csv")  

for col in ['emotion_a', 'emotion', 'situation_a', 'situation']:
    df[col] = df[col].apply(lambda x: ast.literal_eval(str(x)))

# 비교 함수
def evaluate_multilabel(true_col, pred_col, title_prefix):
    # 모든 라벨 수집
    all_labels = sorted(set(label for lst in df[true_col] for label in lst) |
                        set(label for lst in df[pred_col] for label in lst))

    # 바이너리 매트릭스 변환
    def to_bin_matrix(column):
        return df[column].apply(lambda labels: [1 if label in labels else 0 for label in all_labels]).tolist()

    y_true = to_bin_matrix(true_col)
    y_pred = to_bin_matrix(pred_col)

    # 지표 계산
    exact_acc = accuracy_score(y_true, y_pred)
    macro_f1 = f1_score(y_true, y_pred, average='macro')

    print(f"[{title_prefix}] Exact Match Accuracy: {exact_acc:.4f}")
    print(f"[{title_prefix}] Macro F1-score: {macro_f1:.4f}")

    # confusion matrix heatmap
    cm_list = multilabel_confusion_matrix(y_true, y_pred)
    cols = len(all_labels)

    fig, axes = plt.subplots(1, cols, figsize=(4 * cols, 4))
    if cols == 1:
        axes = [axes]

    for i, (label, cm) in enumerate(zip(all_labels, cm_list)):
        ax = axes[i]
        sns.heatmap(cm, annot=True, fmt='d', cmap='Blues', ax=ax,
                    xticklabels=['Pred 0', 'Pred 1'],
                    yticklabels=['True 0', 'True 1'])
        ax.set_title(f"{title_prefix}: {label}")

    plt.tight_layout()
    plt.show()

    return exact_acc, macro_f1


# 감정 비교
emotion_metrics = evaluate_multilabel('emotion_a', 'emotion', 'Emotion')

# 상황 비교
situation_metrics = evaluate_multilabel('situation_a', 'situation', 'Situation')
