import pandas as pd
import matplotlib.pyplot as plt

def plot_label_distribution(
    csv_path: str,
    column: str,
    title: str = None,
):
    df = pd.read_csv(csv_path)

    # 결측 / NONE 제거
    labels = df[column].dropna()
    labels = labels[labels != 'NONE']

    counts = labels.value_counts()

    # 콘솔 출력
    print(f"\n[{column}] label distribution")
    print(counts)

    # 시각화
    plt.figure(figsize=(10, 5))
    counts.plot(kind='bar')
    plt.ylabel('count')
    plt.title(title or f"{column} distribution")
    plt.xticks(rotation=45, ha='right')
    plt.tight_layout()
    plt.show()

plot_label_distribution(
    csv_path="q3.csv",
    column='label',
    title=" Distribution"
)


