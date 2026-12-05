import React, { useState, useEffect, useRef } from 'react';
import { Printer, RefreshCw, Trash2, Info, Hand, Wifi, Search, CheckCircle, BookOpen, Heart, Stamp, X } from 'lucide-react';

// 키워드 기반 조언 데이터베이스
const categorizedAdvice = {
  love: {
    keywords: ['사랑', '이별', '연애', '남자', '여자', '고백', '마음', '짝사랑'],
    list: [
      { text: "사랑은 서로 마주 보는 것이 아니라, 함께 같은 방향을 보는 것이다.", author: "생텍쥐페리" },
      { text: "이별의 아픔은 사랑의 깊이를 증명하는 것이다.", author: "마음 해결소" },
      { text: "가장 좋은 거울은 오래된 친구나 사랑하는 사람의 눈이다.", author: "마음 해결소" },
      { text: "자신을 사랑하는 법을 아는 것이 가장 위대한 사랑이다.", author: "휘트니 휴스턴" }
    ]
  },
  money: {
    keywords: ['돈', '부자', '로또', '가난', '월급', '빚', '통장', '비싸'],
    list: [
      { text: "돈은 좋은 하인이지만 나쁜 주인이다.", author: "프랜시스 베이컨" },
      { text: "만족할 줄 아는 사람은 가난해도 부자다.", author: "노자" },
      { text: "가장 큰 부자는 가장 적게 필요한 사람이다.", author: "소크라테스" },
      { text: "투자 중 가장 수익률이 높은 투자는 자신에 대한 투자다.", author: "워런 버핏" }
    ]
  },
  work: {
    keywords: ['일', '취업', '면접', '직장', '상사', '퇴사', '꿈', '진로', '공부', '성적', '합격'],
    list: [
      { text: "당신이 할 수 있다고 믿든 할 수 없다고 믿든, 믿는 대로 될 것이다.", author: "헨리 포드" },
      { text: "천재는 1%의 영감과 99%의 땀으로 이루어진다.", author: "에디슨" },
      { text: "중요한 것은 속도가 아니라 방향이다.", author: "괴테" },
      { text: "지금 잠을 자면 꿈을 꾸지만, 지금 공부하면 꿈을 이룬다.", author: "명언" }
    ]
  },
  fail: {
    keywords: ['실패', '망했', '틀렸', '포기', '끝', '바닥', '좌절'],
    list: [
      { text: "실패는 다시 시작할 수 있는 기회다. 이번엔 더 현명하게.", author: "헨리 포드" },
      { text: "넘어지는 건 부끄러운 게 아니다. 일어나지 않는 게 부끄러운 것이다.", author: "속담" },
      { text: "가장 어두운 밤도 결국 끝이 나고 해는 떠오른다.", author: "빅토르 위고" },
      { text: "성공이란 열정을 잃지 않고 실패를 거듭할 수 있는 능력이다.", author: "윈스턴 처칠" }
    ]
  },
  stress: {
    keywords: ['힘들', '지쳐', '피곤', '짜증', '우울', '걱정', '불안', '죽고'],
    list: [
      { text: "이 또한 지나가리라.", author: "솔로몬의 반지" },
      { text: "내일은 내일의 태양이 뜬다.", author: "바람과 함께 사라지다" },
      { text: "걱정을 해서 걱정이 없어진다면 걱정이 없겠네.", author: "티베트 속담" },
      { text: "당신은 당신이 생각하는 것보다 더 강하다.", author: "마음 해결소" }
    ]
  }
};

const defaultAdvice = [
  { text: "천리길도 한 걸음부터.", author: "노자" },
  { text: "자신을 믿으세요. 당신은 이미 충분히 잘하고 있습니다.", author: "마음 해결소" },
  { text: "휴식은 게으름이 아닙니다. 더 멀리 가기 위한 준비입니다.", author: "마음 해결소" },
  { text: "오늘의 힘든 일은 내일의 추억이 될 거예요.", author: "마음 해결소" },
  { text: "완벽하지 않아도 괜찮아요. 꾸준함이 답입니다.", author: "마음 해결소" },
  { text: "다른 사람과 비교하지 마세요. 당신만의 속도가 있습니다.", author: "마음 해결소" },
  { text: "피할 수 없으면 즐겨라.", author: "로버트 엘리엇" },
  { text: "중요한 것은 꺾이지 않는 마음입니다.", author: "김혁규(Deft)" }
];

// 영수증 컴포넌트
const DraggableReceipt = ({ data, onMouseDown, isActive, onStamp }) => {
  const { worry, advice, date, id, x, y, zIndex, keyword, isStamped, purchaseCount } = data;

  return (
    <div 
      onMouseDown={(e) => onMouseDown(e, id)}
      onTouchStart={(e) => onMouseDown(e, id)}
      className={`absolute w-72 bg-white p-5 font-mono text-sm shadow-xl cursor-move select-none animate-eject-up origin-bottom transition-all duration-200 ${isActive ? 'shadow-2xl scale-[1.02]' : ''}`}
      style={{ 
        left: x, 
        top: y, 
        zIndex: zIndex,
        touchAction: 'none'
      }}
    >
      {/* 도장 효과 (조건부 렌더링) */}
      {isStamped && (
        <div className="absolute top-1/3 right-4 transform rotate-[-15deg] opacity-80 z-20 pointer-events-none animate-stamp-in">
          <div className="border-4 border-red-600 rounded-full w-24 h-24 flex items-center justify-center">
            <div className="text-red-600 text-center">
              <Heart className="w-8 h-8 mx-auto fill-red-600" />
              <span className="text-[10px] font-bold uppercase block mt-1">VERY GOOD</span>
              <span className="text-[8px] block">{date.split(' ')[0]}</span>
            </div>
          </div>
        </div>
      )}

      {/* 톱니 모양 상단 */}
      <div 
        className="absolute top-0 left-0 w-full h-2 bg-gray-100"
        style={{
            background: "linear-gradient(45deg, transparent 33.333%, #ffffff 33.333%, #ffffff 66.667%, transparent 66.667%), linear-gradient(-45deg, transparent 33.333%, #ffffff 33.333%, #ffffff 66.667%, transparent 66.667%)",
            backgroundSize: "12px 20px",
            backgroundPosition: "0 -10px",
            top: "-10px"
        }}
      ></div>

      {/* 영수증 내용 */}
      <div className="text-center mb-3 pointer-events-none">
        <div className="flex justify-center mb-1">
            <Printer size={20} className="text-gray-600" />
        </div>
        <h2 className="text-lg font-bold uppercase tracking-wider border-b-2 border-dashed border-gray-300 pb-2">마음 해결소</h2>
        <p className="text-[10px] mt-1 text-gray-500">서울시 마음구 평온동 777-1</p>
        <p className="text-[10px] text-gray-500">Server: HEART-API v2.4</p>
      </div>

      <div className="mb-3 text-[10px] flex justify-between pointer-events-none">
        <span>{date}</span>
        <span>NO.{String(id).slice(-4)}</span>
      </div>

      <div className="border-b-2 border-dashed border-gray-300 mb-3 pointer-events-none"></div>

      <div className="mb-3 pointer-events-none">
        <p className="text-[10px] text-gray-500 mb-1">고민 (ITEM)</p>
        <p className="font-bold text-md leading-tight break-words">{worry}</p>
        {keyword && <p className="text-[10px] text-blue-500 mt-1">Detected: #{keyword}</p>}
      </div>

      {/* 비용 -> 재구매 변경 */}
      <div className="flex justify-between mb-3 text-xs pointer-events-none">
        <span>재구매 (Re-Order)</span>
        <span className="font-bold">{purchaseCount} 회</span>
      </div>

      <div className="border-b-2 border-dashed border-gray-300 mb-3 pointer-events-none"></div>

      <div className="mb-4 pointer-events-none">
        <p className="text-[10px] text-gray-500 mb-2 text-center">::: 처방전 :::</p>
        <p className="text-sm font-medium text-center leading-relaxed whitespace-pre-wrap">
          "{advice.text}"
        </p>
        <p className="text-right text-[10px] text-gray-500 mt-2">- {advice.author} -</p>
      </div>

      {/* 도장 버튼 */}
      {!isStamped && (
          <div className="mb-4 flex justify-center">
              <button 
                onClick={(e) => { e.stopPropagation(); onStamp(id); }}
                className="group flex items-center gap-1 text-[10px] border border-gray-300 px-2 py-1 rounded hover:border-red-400 hover:text-red-500 transition-colors bg-gray-50"
              >
                  <Stamp size={12} className="group-hover:rotate-12 transition-transform" />
                  <span>이 처방 스크랩하기</span>
              </button>
          </div>
      )}

      <div className="text-center pointer-events-none">
        <div className="flex justify-center mb-1 opacity-70">
            <div className="h-6 w-40 flex items-end justify-center space-x-0.5 overflow-hidden">
                {[...Array(30)].map((_, i) => (
                    <div key={i} className={`bg-black h-full`} style={{width: Math.random() > 0.5 ? '2px' : '1px', height: Math.random() > 0.5 ? '100%' : '80%'}}></div>
                ))}
            </div>
        </div>
        <p className="text-[10px] text-gray-400">Thank You</p>
      </div>

      {/* 톱니 모양 하단 */}
      <div 
        className="absolute bottom-0 left-0 w-full h-3"
        style={{
            background: "linear-gradient(45deg, transparent 33.333%, #ffffff 33.333%, #ffffff 66.667%, transparent 66.667%), linear-gradient(-45deg, transparent 33.333%, #ffffff 33.333%, #ffffff 66.667%, transparent 66.667%)",
            backgroundSize: "12px 20px",
            backgroundPosition: "0 10px",
            bottom: "-10px",
            transform: "rotate(180deg)"
        }}
      ></div>
    </div>
  );
};

// 노트북(스크랩북) 컴포넌트
const NotebookModal = ({ isOpen, onClose, savedItems }) => {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4 backdrop-blur-sm animate-fade-in">
      <div className="bg-[#f5f5dc] w-full max-w-2xl h-[80vh] rounded-r-2xl rounded-l-md shadow-2xl flex flex-col relative overflow-hidden border-l-[12px] border-l-[#5c4033] border-y-4 border-y-[#d2b48c] border-r-4 border-r-[#d2b48c]">
        {/* 책갈피 끈 */}
        <div className="absolute top-0 left-8 w-4 h-24 bg-red-800 shadow-md rounded-b-full z-20"></div>

        <div className="p-6 border-b border-[#d3c4a9] flex justify-between items-center bg-[#efe5cd]">
          <div>
            <h2 className="text-2xl font-bold text-[#5c4033] font-serif flex items-center gap-2">
              <BookOpen className="text-[#8b4513]" /> 걱정 공책
            </h2>
            <p className="text-xs text-[#8b4513] mt-1">마음에 들어서 도장을 찍어둔 영수증 모음집</p>
          </div>
          <button onClick={onClose} className="p-2 hover:bg-[#d3c4a9] rounded-full transition-colors">
            <X className="text-[#5c4033]" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-6 font-mono">
          {savedItems.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-[#8b4513] opacity-50 gap-4">
              <Stamp size={48} />
              <p>아직 스크랩된 영수증이 없습니다.</p>
              <p className="text-sm">마음에 드는 영수증에 도장을 찍어보세요.</p>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {savedItems.map((item) => (
                <div key={item.id} className="bg-white p-4 shadow-md transform rotate-1 hover:rotate-0 transition-transform relative">
                   {/* 고정 테이프 효과 */}
                   <div className="absolute -top-3 left-1/2 transform -translate-x-1/2 w-24 h-6 bg-yellow-200/50 rotate-2"></div>
                   
                   <div className="flex justify-between text-[10px] text-gray-400 mb-2">
                     <span>{item.date}</span>
                     <span className="text-red-500 font-bold">♥ SCRAPPED</span>
                   </div>
                   <div className="border-b border-dashed border-gray-200 mb-2"></div>
                   <p className="text-xs font-bold mb-2 text-gray-800">{item.worry}</p>
                   <p className="text-xs text-gray-600 bg-gray-50 p-2 rounded italic">"{item.advice.text}"</p>
                   <div className="mt-2 text-right text-[10px] text-gray-500">- {item.advice.author} -</div>
                   <div className="mt-2 text-[10px] text-blue-600 font-bold text-right">재구매(조회) {item.purchaseCount}회</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default function WorryReceiptApp() {
  const [worryInput, setWorryInput] = useState('');
  const [processStatus, setProcessStatus] = useState('IDLE'); 
  const [receipts, setReceipts] = useState([]);
  const [savedItems, setSavedItems] = useState([]); // 스크랩된 영수증 저장소
  const [isNotebookOpen, setIsNotebookOpen] = useState(false);
  const [trashHover, setTrashHover] = useState(false); // 휴지통 호버 상태
  
  const [dragState, setDragState] = useState({
    isDragging: false,
    id: null,
    offsetX: 0,
    offsetY: 0
  });

  const containerRef = useRef(null);

  // 고급 조언 선택 함수 (재구매 로직 포함)
  const analyzeAndGetAdvice = (input) => {
    // 1. 스크랩북(공책)에서 비슷한 키워드가 있는지 확인 (재구매 로직)
    // 입력된 단어가 포함된 스크랩된 고민이 있는지 확인
    const similarScrap = savedItems.find(item => 
      (item.keyword && input.includes(item.keyword)) || input.includes(item.worry)
    );

    if (similarScrap) {
        // 비슷한 고민이 있으면 저장된 답변 리턴 및 카운트 증가 표시용 데이터 생성
        return { 
            advice: similarScrap.advice, 
            keyword: similarScrap.keyword, 
            isReorder: true, 
            purchaseCount: similarScrap.purchaseCount + 1,
            originalId: similarScrap.id // 원본 ID 참조
        };
    }

    // 2. 없으면 기존 로직대로 랜덤 생성
    let foundCategory = null;
    let foundKeyword = null;

    for (const [category, data] of Object.entries(categorizedAdvice)) {
      for (const key of data.keywords) {
        if (input.includes(key)) {
          foundCategory = category;
          foundKeyword = key;
          break;
        }
      }
      if (foundCategory) break;
    }

    if (foundCategory) {
      const list = categorizedAdvice[foundCategory].list;
      const randomAdvice = list[Math.floor(Math.random() * list.length)];
      return { advice: randomAdvice, keyword: foundKeyword, isReorder: false, purchaseCount: 0 };
    } else {
      const randomAdvice = defaultAdvice[Math.floor(Math.random() * defaultAdvice.length)];
      return { advice: randomAdvice, keyword: null, isReorder: false, purchaseCount: 0 };
    }
  };

  const getCurrentDate = () => {
    const now = new Date();
    return `${now.getFullYear().toString().slice(2)}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')} ${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;
  };

  const handlePrint = (e) => {
    e.preventDefault();
    if (!worryInput.trim()) return;

    setProcessStatus('CONNECTING');
    const currentWorry = worryInput;

    setTimeout(() => {
        setProcessStatus('ANALYSING');
        setTimeout(() => {
            setProcessStatus('PRINTING');
            setTimeout(() => {
                const initialX = window.innerWidth / 2 - 144; 
                const initialY = window.innerHeight * 0.15; 

                setReceipts(prev => {
                    const maxZ = prev.length > 0 ? Math.max(...prev.map(r => r.zIndex)) : 0;
                    const analysisResult = analyzeAndGetAdvice(currentWorry);
                    
                    // 만약 재구매(기존 스크랩된 항목 참조)라면 원본 데이터의 카운트도 올려줘야 함
                    if (analysisResult.isReorder && analysisResult.originalId) {
                        setSavedItems(items => items.map(item => 
                            item.id === analysisResult.originalId 
                            ? { ...item, purchaseCount: item.purchaseCount + 1 } 
                            : item
                        ));
                    }
                    
                    const newReceipt = {
                        id: Date.now(),
                        worry: currentWorry,
                        advice: analysisResult.advice,
                        keyword: analysisResult.keyword,
                        date: getCurrentDate(),
                        x: initialX,
                        y: initialY,
                        zIndex: maxZ + 1,
                        isStamped: false,
                        purchaseCount: analysisResult.purchaseCount
                    };
                    return [...prev, newReceipt];
                });

                setWorryInput('');
                setProcessStatus('IDLE');
            }, 500);
        }, 800);
    }, 800);
  };

  // 도장 찍기 기능
  const handleStamp = (id) => {
    setReceipts(prev => {
        return prev.map(receipt => {
            if (receipt.id === id && !receipt.isStamped) {
                // 도장 찍히면 스크랩북에 저장
                const newItem = {
                    ...receipt,
                    isStamped: true,
                    purchaseCount: receipt.purchaseCount + 1 // 도장 찍는 순간 재구매 1회 증가
                };
                setSavedItems(saved => [...saved, newItem]);
                return newItem;
            }
            return receipt;
        });
    });
  };

  const handleClear = () => {
    if(window.confirm("화면에 나와있는 영수증만 정리할까요? (공책 내용은 유지됩니다)")) {
        setReceipts([]);
    }
  };

  // 드래그 로직
  const handleMouseDown = (e, id) => {
    const isTouch = e.type === 'touchstart';
    const clientX = isTouch ? e.touches[0].clientX : e.clientX;
    const clientY = isTouch ? e.touches[0].clientY : e.clientY;

    const receipt = receipts.find(r => r.id === id);
    if (!receipt) return;

    setReceipts(prev => {
        const maxZ = Math.max(...prev.map(r => r.zIndex), 0);
        return prev.map(r => r.id === id ? { ...r, zIndex: maxZ + 1 } : r);
    });

    setDragState({
      isDragging: true,
      id: id,
      offsetX: clientX - receipt.x,
      offsetY: clientY - receipt.y
    });
  };

  useEffect(() => {
    const handleMouseMove = (e) => {
      if (!dragState.isDragging) return;
      const isTouch = e.type === 'touchmove';
      const clientX = isTouch ? e.touches[0].clientX : e.clientX;
      const clientY = isTouch ? e.touches[0].clientY : e.clientY;

      // 휴지통 위치 감지 (화면 왼쪽 하단)
      const trashZone = { x: 0, y: window.innerHeight - 100, w: 100, h: 100 };
      const isInTrash = clientX < 100 && clientY > window.innerHeight - 100;
      setTrashHover(isInTrash);

      setReceipts(prev => prev.map(r => {
        if (r.id === dragState.id) {
          return { ...r, x: clientX - dragState.offsetX, y: clientY - dragState.offsetY };
        }
        return r;
      }));
    };

    const handleMouseUp = (e) => {
        if (dragState.isDragging) {
             // 드롭 시 휴지통 영역인지 확인
             const isTouch = e.type === 'touchend';
             // touch event는 clientX가 없어서 마지막 위치 기반으로 판별해야함. 
             // 여기서는 간단히 trashHover state로 판별
             if (trashHover) {
                 setReceipts(prev => prev.filter(r => r.id !== dragState.id));
                 setTrashHover(false);
             }
        }
        setDragState(prev => ({ ...prev, isDragging: false, id: null }));
        setTrashHover(false);
    };

    if (dragState.isDragging) {
      window.addEventListener('mousemove', handleMouseMove);
      window.addEventListener('mouseup', handleMouseUp);
      window.addEventListener('touchmove', handleMouseMove);
      window.addEventListener('touchend', handleMouseUp);
    }

    return () => {
      window.removeEventListener('mousemove', handleMouseMove);
      window.removeEventListener('mouseup', handleMouseUp);
      window.removeEventListener('touchmove', handleMouseMove);
      window.removeEventListener('touchend', handleMouseUp);
    };
  }, [dragState, trashHover]);

  return (
    <div className="h-screen bg-gray-100 overflow-hidden relative flex flex-col" ref={containerRef}>
      
      {/* 상단 헤더 */}
      <div className="absolute top-4 left-4 z-10">
        <h1 className="text-2xl font-bold text-gray-800 flex items-center gap-2 bg-white/80 backdrop-blur px-4 py-2 rounded-full shadow-sm">
          <RefreshCw className={processStatus !== 'IDLE' ? "animate-spin" : ""} size={20} /> 
          마음 해결소
        </h1>
        <p className="text-xs text-gray-500 ml-4 mt-1 font-medium hidden sm:block">
            {processStatus === 'IDLE' && "고민을 넣으면 조언이 나옵니다."}
            {processStatus === 'CONNECTING' && "서버에 연결 중..."}
            {processStatus === 'ANALYSING' && "고민 키워드 분석 중..."}
            {processStatus === 'PRINTING' && "처방전 출력 중..."}
        </p>
      </div>

      {/* 정리하기 버튼 */}
      {receipts.length > 0 && (
        <div className="absolute top-4 right-4 z-10">
           <button onClick={handleClear} className="text-xs text-gray-600 hover:text-red-600 bg-white/80 backdrop-blur px-3 py-2 rounded-full shadow-sm flex items-center gap-1 transition-all hover:shadow-md">
                <Trash2 size={14} /> 전체 청소
            </button>
        </div>
      )}
      
      {/* 영수증 캔버스 영역 */}
      <div className="flex-grow relative w-full h-full pointer-events-none z-0">
         <div className="pointer-events-auto w-full h-full">
            {receipts.map((receipt) => (
                <DraggableReceipt 
                    key={receipt.id} 
                    data={receipt} 
                    onMouseDown={handleMouseDown}
                    onStamp={handleStamp}
                    isActive={dragState.id === receipt.id}
                />
            ))}
            {receipts.length === 0 && processStatus === 'IDLE' && (
                <div className="absolute top-1/3 left-1/2 transform -translate-x-1/2 -translate-y-1/2 text-center text-gray-400 opacity-50 pointer-events-none">
                   <Hand className="mx-auto mb-2 animate-bounce" size={32} />
                   <p className="text-sm">발급된 영수증은<br/>자유롭게 옮길 수 있습니다.</p>
                </div>
            )}
         </div>
      </div>

      {/* 좌측 하단 휴지통 영역 */}
      <div 
        className={`absolute bottom-0 left-0 w-32 h-32 flex items-center justify-center transition-colors duration-300 rounded-tr-full z-10
            ${trashHover ? 'bg-red-100/80 border-t-2 border-r-2 border-red-400' : 'bg-transparent'}`}
      >
        <div className={`flex flex-col items-center transition-all duration-300 ${trashHover ? 'scale-125 text-red-600' : 'text-gray-400 opacity-50'}`}>
            <Trash2 size={32} />
            <span className="text-[10px] font-bold mt-1">{trashHover ? '놓아서 삭제' : '드래그 삭제'}</span>
        </div>
      </div>

      {/* 우측 하단 공책 버튼 */}
      <div className="absolute bottom-8 right-8 z-30">
        <button 
            onClick={() => setIsNotebookOpen(true)}
            className="group bg-[#5c4033] text-[#efe5cd] p-4 rounded-full shadow-xl hover:bg-[#4a332a] transition-all hover:scale-110 active:scale-95 flex items-center gap-2 border-2 border-[#8b4513]"
        >
            <BookOpen size={24} />
            <span className="font-bold text-xs hidden sm:block">걱정 공책 ({savedItems.length})</span>
            {savedItems.length > 0 && (
                <span className="absolute -top-2 -right-2 bg-red-500 text-white text-[10px] font-bold w-6 h-6 rounded-full flex items-center justify-center shadow-md animate-bounce">
                    {savedItems.length}
                </span>
            )}
        </button>
      </div>

      {/* 하단 기계 영역 */}
      <div className="relative w-full z-20 flex justify-center items-end pb-4 pointer-events-none">
        <div className="w-full max-w-md pointer-events-auto">
            
            <div className="bg-gray-800 rounded-t-3xl p-6 shadow-2xl border-t-4 border-gray-700 relative">
                
                {/* Paper Slot */}
                <div className="absolute -top-3 left-1/2 transform -translate-x-1/2 w-3/4 h-4 bg-gray-900 rounded-full shadow-inner border border-gray-700 overflow-hidden">
                     <div className="absolute w-full h-1 bg-black top-1.5 opacity-50"></div>
                </div>

                {/* Screen Area */}
                <div className="bg-[#cfd8dc] p-4 rounded-lg shadow-inner border-4 border-gray-600 mt-2 relative overflow-hidden">
                    {/* Scan Line Effect */}
                    {processStatus !== 'IDLE' && (
                        <div className="absolute inset-0 bg-green-500/10 z-0 animate-pulse pointer-events-none"></div>
                    )}
                    
                    <form onSubmit={handlePrint} className="flex flex-col gap-3 relative z-10">
                        <div className="flex justify-between items-center">
                             <label className="text-xs font-bold text-gray-600 uppercase tracking-wider flex items-center gap-1">
                                <Info size={12} /> 고민 입력 (Input)
                            </label>
                            <div className="flex items-center gap-1">
                                <div className={`w-2 h-2 rounded-full transition-colors duration-300 
                                    ${processStatus === 'IDLE' ? 'bg-green-500' : 
                                      processStatus === 'CONNECTING' ? 'bg-yellow-500 animate-ping' :
                                      processStatus === 'ANALYSING' ? 'bg-blue-500 animate-pulse' : 'bg-red-500'}`}>
                                </div>
                                <span className="text-[10px] font-mono text-gray-500 w-16 text-right">
                                    {processStatus === 'IDLE' && 'READY'}
                                    {processStatus === 'CONNECTING' && 'CONNECTING'}
                                    {processStatus === 'ANALYSING' && 'SEARCHING'}
                                    {processStatus === 'PRINTING' && 'PRINTING'}
                                </span>
                            </div>
                        </div>
                       
                        <textarea
                            value={worryInput}
                            onChange={(e) => setWorryInput(e.target.value)}
                            placeholder="당신의 고민을 여기에..."
                            className="w-full bg-[#eef1f3] border-2 border-gray-400 p-2 rounded font-mono text-sm focus:outline-none focus:border-blue-500 transition-colors resize-none h-16 disabled:opacity-50"
                            disabled={processStatus !== 'IDLE'}
                            maxLength={100}
                        />
                        
                        <button 
                            type="submit"
                            disabled={processStatus !== 'IDLE' || !worryInput.trim()}
                            className={`py-3 px-4 rounded font-bold uppercase tracking-widest shadow-lg transform active:scale-95 transition-all flex justify-center items-center gap-2 text-sm
                                ${processStatus !== 'IDLE' || !worryInput.trim() 
                                    ? 'bg-gray-400 text-gray-200 cursor-not-allowed' 
                                    : 'bg-blue-600 hover:bg-blue-500 text-white border-b-4 border-blue-800 hover:border-blue-700'}`}
                        >
                            {processStatus === 'IDLE' ? (
                                <>
                                    <Printer size={16} />
                                    발급하기
                                </>
                            ) : (
                                <>
                                    {processStatus === 'CONNECTING' && <Wifi size={16} className="animate-pulse" />}
                                    {processStatus === 'ANALYSING' && <Search size={16} className="animate-bounce" />}
                                    {processStatus === 'PRINTING' && <CheckCircle size={16} />}
                                    <span className="ml-1">
                                        {processStatus === 'CONNECTING' && "연결 중..."}
                                        {processStatus === 'ANALYSING' && "분석 중..."}
                                        {processStatus === 'PRINTING' && "출력 중..."}
                                    </span>
                                </>
                            )}
                        </button>
                    </form>
                </div>

                <div className="mt-3 flex justify-between items-center px-2 opacity-50">
                    <div className="text-[10px] text-white font-mono">HEART-PRINTER v3.0</div>
                    <div className="flex gap-1">
                         {[1,2,3,4].map(i => <div key={i} className="w-1 h-4 bg-gray-900 rounded-sm"></div>)}
                    </div>
                </div>

            </div>
        </div>
      </div>

      {/* 걱정 공책 모달 */}
      <NotebookModal 
        isOpen={isNotebookOpen} 
        onClose={() => setIsNotebookOpen(false)} 
        savedItems={savedItems} 
      />

      <style>{`
        @keyframes eject-up {
          0% { transform: translateY(100%); opacity: 0; }
          100% { transform: translateY(0); opacity: 1; }
        }
        .animate-eject-up {
          animation: eject-up 1s cubic-bezier(0.2, 0.8, 0.2, 1) forwards;
        }
        @keyframes stamp-in {
          0% { transform: scale(2) rotate(15deg); opacity: 0; }
          50% { transform: scale(0.9) rotate(-15deg); opacity: 1; }
          100% { transform: scale(1) rotate(-15deg); opacity: 0.8; }
        }
        .animate-stamp-in {
            animation: stamp-in 0.3s cubic-bezier(0.175, 0.885, 0.32, 1.275) forwards;
        }
        @keyframes fade-in {
            from { opacity: 0; }
            to { opacity: 1; }
        }
        .animate-fade-in {
            animation: fade-in 0.2s ease-out forwards;
        }
      `}</style>
    </div>
  );
}