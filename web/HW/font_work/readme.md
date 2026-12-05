# 소개

한글 폰트 ttf, otf 형식을 임베디드 픽셀폰트화 시키는 튜토리얼

# 요구 사항
- otf2bdf([link](https://github.com/jirutka/otf2bdf))
- tools/font/bdfconv([link](https://github.com/olikraus/u8g2/tree/master/tools/font/bdfconv))

위 항목들을 cmake를 통해 빌드, exe 파일이 동일 폴더 내에 위치해야함.

# 파일 설명
- main.py: 메인 실행 파일. cmd를 통해 인자 전달 사용/내부 코드에서 인자 수정 후 사용 필요
```
#이 경우, 폰트 이름_폰트크기 형태로 최종 결과물이 저장
python main.py \\
--문자_서브셋 지정_이름
--폰트 이름 --폰트 크기

```
- map.py: 사용하는 글자들을 파악해 문자 서브셋을 만들고 16진수로 변환합니다. csv파일이라면, 특정 컬럼을 지정해야합니다. txt 파일이라면 별도 설정이 없습니다. 지정이 없는 경우, 단순 유니코드 범위로 지정됩니다. 
- build.py: map을 통해 bdf를 생성하고, 이를 통해 최종적으로 사용되는 폰트 파일을 생성합니다. 해당 파일을 임베디드 개발 시 사용하면 됩니다. 

# 참고 자료
[조합형 글꼴](https://blog.peremen.name/entry/%EC%A1%B0%ED%95%A9%ED%98%95-%EA%B8%80%EA%BC%B4%EC%9D%98-%EA%B8%B0%EC%88%A0-%EB%B6%84%EC%84%9D/)

[Display Unicode in Arduino](https://www.instructables.com/Display-Unicode-in-Arduino/)

[Adobe-KR-9](https://github.com/adobe-type-tools/Adobe-KR)