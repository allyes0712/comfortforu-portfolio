"""기존 모듈 경로에서 평가를 실행하는 호출자를 지원한다."""
from .moderation.evaluate_moderation import CASES, CONTEXT_PAIRS, QUALITY_CASES, FRESH_CASES, evaluate, summarize, main


if __name__ == "__main__":
    main()
