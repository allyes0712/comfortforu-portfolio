# 임베디드 화면용 한글 픽셀 글꼴

작은 화면에 명언을 표시하기 위해, 텍스트에서 실제로 쓰는 글자만 골라 C 배열 형태의 글꼴로 변환합니다. 이 폴더에는 변환 스크립트와 크기별로 생성한 `.c` 파일이 있습니다.

## 변환 순서

1. Windows에서 `otf2bdf.exe`와 `bdfconv.exe`를 준비합니다. [otf2bdf](https://github.com/jirutka/otf2bdf) · [u8g2의 bdfconv](https://github.com/olikraus/u8g2/tree/master/tools/font/bdfconv)
2. [map.py](map.py)의 `INPUT_CSV`와 `TARGET_COLS`를 지정하고 이 폴더에서 `python map.py`를 실행합니다. 기본 ASCII 범위와 CSV에 등장한 글자의 코드값이 `map_cmd.txt`에 저장됩니다.
3. [build.py](build.py)의 `ROOT`, `MSYS2_ROOT`, 입력 글꼴 경로와 크기(`SIZE`)를 환경에 맞게 설정합니다. `ROOT` 아래에 변환 도구와 글꼴, `map_cmd.txt`를 두고 `python build.py`를 실행하면 BDF를 거쳐 임베디드 코드에 포함할 C 배열이 생성됩니다.

## 참고 자료

[조합형 한글 글꼴의 구조](https://blog.peremen.name/entry/%EC%A1%B0%ED%95%A9%ED%98%95-%EA%B8%80%EA%BC%B4%EC%9D%98-%EA%B8%B0%EC%88%A0-%EB%B6%84%EC%84%9D/) · [Arduino에서 유니코드 표시하기](https://www.instructables.com/Display-Unicode-in-Arduino/) · [Adobe-KR-9 문자 집합](https://github.com/adobe-type-tools/Adobe-KR)
