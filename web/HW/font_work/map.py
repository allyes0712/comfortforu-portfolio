import csv

# 설정
INPUT_CSV = 'quote.csv'
TARGET_COLS = ['contents', 'author', 'source']

def create_hex_map():
    # 1. 기본 아스키(영어/숫자/기호)는 범위로 지정 (32~126)
    unique_chars = set()
    
    try:
        with open(INPUT_CSV, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                for col in TARGET_COLS:
                    if row.get(col):
                        unique_chars.update(row[col])
        
        # 2. 한글 및 기타 문자만 16진수로 변환
        hex_list = []
        for char in sorted(list(unique_chars)):
            code = ord(char)
            if code > 126: # 아스키 범위 밖(한글 등)만 추가
                hex_list.append(f"${code:X}") # $AC00 형태로 변환

        # 3. bdfconv용 명령어 옵션 만들기
        # 기본 아스키 범위(32-126) + 우리가 추출한 한글 코드들
        map_str = "32-126," + ",".join(hex_list)
        
        # 4. 파일로 저장 (명령어가 너무 길어서 파일로 저장하는게 안전)
        with open("map_cmd.txt", "w", encoding="utf-8") as f:
            f.write(map_str)
            
        print(f"✅ 완료! map_cmd.txt 파일이 생성되었습니다.")
        print(f"추출된 글자 수(한글 등): {len(hex_list)}개")
        
    except Exception as e:
        print(f"에러: {e}")

if __name__ == "__main__":
    create_hex_map()