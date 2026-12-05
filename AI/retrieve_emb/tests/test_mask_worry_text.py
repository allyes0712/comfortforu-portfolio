import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from retrieve_emb.mask_worry_text import mask_text


class Token:
    def __init__(self, form, tag, start):
        self.form, self.tag, self.start, self.len = form, tag, start, len(form)


class KiwiStub:
    def tokenize(self, value):
        start = value.index("제주도")
        return [Token("제주도", "NNP", start), Token("불합격", "NNG", value.index("불합격"))]


def test_mask_preserves_event_and_particles():
    masked, names, numbers = mask_text("제주도에서 2025년 3월 시험에 불합격했어요.", KiwiStub())
    assert masked == "[명칭]에서 [숫자]년 [숫자]월 시험에 불합격했어요."
    assert names == ["제주도"]
    assert numbers == ["2025", "3"]


def test_domain_terms_are_masked_but_structural_counts_stay_visible():
    value = "AI 때문에 1인 스튜디오에서 웹툰을 3세대가 함께 봐요."
    class GenericKiwi:
        def tokenize(self, value):
            return [Token("AI", "NNP", 0), Token("웹툰", "NNP", value.index("웹툰"))]

    masked, names, numbers = mask_text(value, GenericKiwi())
    assert masked == "[명칭] 때문에 1인 스튜디오에서 [명칭]을 3세대가 함께 봐요."
    assert names == ["AI", "웹툰"]
    assert numbers == []
