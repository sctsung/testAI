import pandas as pd
import uvicorn
import requests
import io
from fastapi import FastAPI, Query, HTTPException
from pydantic import BaseModel
from typing import List

# --- 1. 설정 및 전역 변수 ---

# TODO: 이 URL을 실제 GitHub에 업로드된 Excel 파일의 'Raw' URL로 변경해주세요.
# 예: "https://github.com/user/repo/raw/main/faq.xlsx"
EXCEL_URL = "https://github.com/sctsung/Rocket.Chat/raw/test_devin/RocketChat_社内QAシート.xlsx"

# Pandas DataFrame을 저장할 전역 변수
faq_df = None

# --- 2. Pydantic 모델 정의 (API 응답 구조) ---

class SearchResult(BaseModel):
    """개별 검색 결과를 위한 모델"""
    question: str
    answer: str

class SearchResponse(BaseModel):
    """최종 API 응답을 위한 모델"""
    results: List[SearchResult]


# --- 3. FastAPI 앱 초기화 ---

app = FastAPI(
    title="FAQ Chatbot API",
    description="Excel 파일을 소스로 사용하는 FAQ 챗봇을 위한 REST API",
    version="1.0.0",
)


# --- 4. 데이터 로딩 함수 (수정됨) ---

def load_faq_data():
    """
    지정된 URL에서 Excel 파일을 로드하여 Pandas DataFrame으로 변환합니다.
    서버 시작 시 한 번만 호출됩니다.
    """
    global faq_df
    try:
        print(f"'{EXCEL_URL}'에서 FAQ 데이터를 다운로드합니다...")
        response = requests.get(EXCEL_URL)
        response.raise_for_status()  # HTTP 오류가 발생하면 예외를 발생시킵니다.

        print("데이터를 메모리에서 로딩합니다...")
        # 다운로드한 바이너리 데이터를 메모리 내 파일처럼 사용합니다.
        excel_file = io.BytesIO(response.content)

        # 메모리 내 파일로부터 Excel 데이터를 읽어옵니다.
        faq_df = pd.read_excel(
            excel_file,
            header=None,
            usecols=[1, 2, 3],  # 0-based index: B=1, C=2, D=3
            names=['category', 'question', 'answer'],
            engine='openpyxl'  # .xlsx 파일을 읽기 위한 엔진 지정
        )
        
        # 필수 데이터가 없는 행은 제거합니다.
        faq_df.dropna(subset=['category', 'question', 'answer'], inplace=True)
        
        # 데이터 타입을 문자열로 확실하게 변환합니다.
        faq_df['category'] = faq_df['category'].astype(str)
        faq_df['question'] = faq_df['question'].astype(str)
        faq_df['answer'] = faq_df['answer'].astype(str)

        print("FAQ 데이터 로딩 및 전처리 완료.")
        print(f"총 {len(faq_df)}개의 FAQ 항목이 로드되었습니다.")

    except requests.exceptions.RequestException as e:
        print(f"오류: FAQ 데이터 다운로드에 실패했습니다. URL을 확인해주세요. {e}")
    except Exception as e:
        print(f"오류: FAQ 데이터 처리 중 에러가 발생했습니다. {e}")


# --- 5. FastAPI 이벤트 핸들러 ---

@app.on_event("startup")
async def startup_event():
    """
    FastAPI 애플리케이션이 시작될 때 실행됩니다.
    """
    load_faq_data()


# --- 6. API 엔드포인트 정의 ---

@app.get("/search", response_model=SearchResponse, tags=["FAQ"])
async def search_faq(
    category: str = Query(..., description="검색할 카테고리 (B열)"),
    question: str = Query(..., description="검색할 질문 키워드 (C열)")
):
    """
    지정된 카테고리 내에서 질문 키워드를 포함하는 FAQ 항목을 검색합니다.
    - **category**: 카테고리는 정확히 일치해야 합니다 (대소문자 무관).
    - **question**: 질문은 키워드를 포함하면 검색됩니다 (부분 일치, 대소문자 무관).
    """
    if faq_df is None:
        raise HTTPException(
            status_code=503,
            detail="서버 에러: FAQ 데이터를 로드하지 못했습니다. 서버 로그를 확인해주세요."
        )

    # 검색을 위해 입력값을 소문자로 변환
    category_lower = category.lower()
    question_lower = question.lower()

    # 1. 카테고리 필터링 (대소문자 무관, 정확히 일치)
    category_mask = faq_df['category'].str.lower() == category_lower

    # 2. 질문 필터링 (대소문자 무관, 부분 일치)
    question_mask = faq_df['question'].str.lower().str.contains(question_lower, na=False)

    # 두 조건을 모두 만족하는 결과 필터링
    results_df = faq_df[category_mask & question_mask]

    # DataFrame 결과를 Pydantic 모델에 맞는 딕셔너리 리스트로 변환
    search_results = results_df[['question', 'answer']].to_dict('records')

    # 최종 응답 형식으로 반환
    return {"results": search_results}


# --- 7. 서버 실행 (로컬 테스트용) ---

if __name__ == "__main__":
    # 터미널에서 'uvicorn main:app --reload' 명령으로 실행할 수 있습니다.
    uvicorn.run(app, host="0.0.0.0", port=8000)
