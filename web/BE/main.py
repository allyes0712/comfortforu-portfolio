import chromadb
from sentence_transformers import SentenceTransformer
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- 1. AI 두뇌 & 기억 저장소 준비 ---

# (1) 임베딩 모델 로딩 (텍스트 -> 숫자 변환기)
# 처음 실행 시 다운로드 시간이 좀 걸립니다.
print("AI 모델 로딩 중... 잠시만 기다려주세요.")
model = SentenceTransformer('BAAI/bge-m3') 
print("AI 모델 준비 완료!")

# (2) ChromaDB (Vector DB) 준비 - 메모리 모드 (껐다 켜면 날아감, 실습용)
chroma_client = chromadb.Client()
collection = chroma_client.create_collection(name="movies")

# --- 2. 데이터 준비 (PostgreSQL 대용) ---

# 실제로는 DB에 있을 데이터
movies_data = [
    {"id": 1, "title": "인셉션", "desc": "꿈 속에서 기억을 조작하는 SF 액션", "genre": "SF"},
    {"id": 2, "title": "타이타닉", "desc": "침몰하는 배 위에서 피어난 영원한 사랑", "genre": "로맨스"},
    {"id": 3, "title": "컨저링", "desc": "귀신 들린 집에서 벌어지는 무서운 이야기", "genre": "공포"},
    {"id": 4, "title": "극한직업", "desc": "치킨집을 위장 창업한 형사들의 코미디", "genre": "코미디"},
    {"id": 5, "title": "셔터 아일랜드", "desc": "정신병동 고립된 섬, 충격적인 반전 스릴러", "genre": "스릴러"},
    {"id": 6, "title": "라라랜드", "desc": "재즈 피아니스트와 배우 지망생의 꿈과 사랑", "genre": "로맨스"},
    {"id": 7, "title": "로미오와 줄리엣", "desc": "적대하는 가문 사이에서 피어난 금단의 사랑", "genre": "로맨스"},
      {"id": 8, "title": "지금 만나러 갑니다", "desc": "무난하고 평범한 이별, 그리고 그 이후의 이야기", "genre": "로맨스"},
]

# --- 3. API 엔드포인트 ---

# [초기화] 영화 데이터를 Vector DB에 넣기 (Admin용 기능)
@app.post("/init-db")
def init_db():
    ids = [str(m["id"]) for m in movies_data] # ID는 문자열이어야 함
    documents = [m["desc"] for m in movies_data] # 벡터화할 텍스트 (줄거리)
    metadatas = [{"title": m["title"], "genre": m["genre"]} for m in movies_data] # 부가 정보
    
    # 여기서 AI 모델이 줄거리를 벡터(숫자)로 변환해서 저장함
    embeddings = model.encode(documents).tolist()
    
    collection.add(
        ids=ids,
        embeddings=embeddings,
        metadatas=metadatas,
        documents=documents
    )
    return {"message": f"{len(movies_data)}개의 영화가 Vector DB에 저장되었습니다."}

# [검색] 사용자의 기분에 맞는 영화 추천 (필터링 포함)
class SearchRequest(BaseModel):
    query: str
    user_dislike_ids: List[str] = [] # 사용자가 싫어하는 영화 ID 목록

@app.post("/recommend")
def recommend_movies(req: SearchRequest):
    # 1. 사용자의 질문을 벡터로 변환
    query_vector = model.encode([req.query]).tolist()
    
    # 2. Vector DB 검색 (Over-fetching 전략)
    # 우리는 2개를 보여주고 싶지만, 필터링을 고려해서 넉넉하게 5개를 가져옴
    results = collection.query(
        query_embeddings=query_vector,
        n_results=5 
    )
    
    # ChromaDB 결과가 좀 복잡해서 깔끔하게 정리
    candidates = []
    for i in range(len(results['ids'][0])):
        candidates.append({
            "id": results['ids'][0][i],
            "title": results['metadatas'][0][i]['title'],
            "desc": results['documents'][0][i],
            "score": results['distances'][0][i] # 거리(작을수록 유사함)
        })
        
    # 3. Post-filtering (조회 후 필터링)
    # FastAPI 메모리 상에서 '싫어요' 목록을 제거
    final_recommendations = []
    for movie in candidates:
        if movie["id"] in req.user_dislike_ids:
            continue # 싫어하는 영화면 건너뜀
        final_recommendations.append(movie)
        
    # 4. 최종적으로 상위 2개만 반환
    return final_recommendations[:2]