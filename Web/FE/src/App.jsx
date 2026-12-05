import React, { useState, useEffect, useRef } from 'react';
import { RefreshCw, Trash2, Hand, BookOpen } from 'lucide-react';
import { categorizedAdvice, defaultAdvice } from './data/data';
import DraggableReceipt from './components/DraggableReceipt';
import NotebookModal from './components/NotebookModal';
import Printer from './components/Printer';

export default function App() {
  const [worryInput, setWorryInput] = useState('');
  const [processStatus, setProcessStatus] = useState('IDLE');
  const [receipts, setReceipts] = useState([]);
  const [savedItems, setSavedItems] = useState([]);
  const [isNotebookOpen, setIsNotebookOpen] = useState(false);
  const [trashHover, setTrashHover] = useState(false);

  const [dragState, setDragState] = useState({
    isDragging: false,
    id: null,
    offsetX: 0,
    offsetY: 0
  });

  const containerRef = useRef(null);

  const analyzeAndGetAdvice = (input) => {
    const similarScrap = savedItems.find(item =>
      (item.keyword && input.includes(item.keyword)) || input.includes(item.worry)
    );

    if (similarScrap) {
      return {
        advice: similarScrap.advice,
        keyword: similarScrap.keyword,
        isReorder: true,
        purchaseCount: similarScrap.purchaseCount + 1,
        originalId: similarScrap.id
      };
    }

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

  const handleStamp = (id) => {
    setReceipts(prev => {
      return prev.map(receipt => {
        if (receipt.id === id) {
          const newStampedState = !receipt.isStamped;

          const newItem = {
            ...receipt,
            isStamped: newStampedState,
            purchaseCount: newStampedState ? receipt.purchaseCount + 1 : receipt.purchaseCount
          };

          setSavedItems(saved => {
            if (newStampedState) {
              if (saved.some(item => item.id === newItem.id)) {
                return saved;
              }
              return [...saved, newItem];
            }
            else { return saved.filter(item => item.id !== newItem.id) }
          });

          return newItem;
        }
        return receipt;
      });
    });
  };

  const handleClear = () => {
    if (window.confirm("화면에 나와있는 영수증만 정리할까요? (공책 내용은 유지됩니다)")) {
      setReceipts([]);
    }
  };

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

      setReceipts(prev => prev.map(r => {
        if (r.id === dragState.id) {
          return { ...r, x: clientX - dragState.offsetX, y: clientY - dragState.offsetY };
        }
        return r;
      }));

      const trashZone = { x: 0, y: window.innerHeight - 100, w: 100, h: 100 };
      const isInTrash = clientX < 100 && clientY > window.innerHeight - 100;
      setTrashHover(isInTrash);
    };

    const handleMouseUp = (e) => {
      if (dragState.isDragging) {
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
      window.addEventListener('touchmove', handleMouseMove, { passive: false });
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

      <div className="absolute top-4 left-4 z-10">
        <h1 className="text-2xl font-pixel text-gray-800 flex items-center gap-2 bg-white/80 backdrop-blur px-4 py-2 rounded-full shadow-sm">
          <RefreshCw className={processStatus !== 'IDLE' ? "animate-spin" : ""} size={20} />
          고민 티켓 발급기
        </h1>
        <p className="text-xs text-gray-500 ml-4 mt-1 font-pixel hidden sm:block">
          {processStatus === 'IDLE' && "고민을 넣으면 조언이 나옵니다."}
          {processStatus === 'CONNECTING' && "서버에 연결 중..."}
          {processStatus === 'ANALYSING' && "고민 키워드 분석 중..."}
          {processStatus === 'PRINTING' && "어디로 가야 할 지 출력 중..."}
        </p>
      </div>

      {receipts.length > 0 && (
        <div className="absolute top-4 right-4 z-10">
          <button onClick={handleClear} className="text-xs text-gray-600 font-pixel hover:text-red-600 bg-white/80 backdrop-blur px-3 py-2 rounded-full shadow-sm flex items-center gap-1 transition-all hover:shadow-md">
            <Trash2 size={14} /> 전체 청소
          </button>
        </div>
      )}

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
            <div className="absolute top-1/3 font-pixel left-1/2 transform -translate-x-1/2 -translate-y-1/2 text-center text-gray-400 opacity-50 pointer-events-none">
              <Hand className="mx-auto mb-2 animate-bounce" size={32} />
              <p className="text-sm">발급된 영수증은<br />자유롭게 옮길 수 있습니다.</p>
            </div>
          )}
        </div>
      </div>

      <div
        className={`absolute bottom-0 left-0 w-32 h-32 flex items-center justify-center transition-colors duration-300 rounded-tr-full z-10
            ${trashHover ? 'bg-red-100/80 border-t-2 border-r-2 border-red-400' : 'bg-transparent'}`}
      >
        <div className={`flex flex-col items-center transition-all duration-300 ${trashHover ? 'scale-125 text-red-600' : 'text-gray-400 opacity-50'}`}>
          <Trash2 size={32} />
          <span className="text-[10px] font-pixel mt-1">{trashHover ? '놓아서 삭제' : '드래그 삭제'}</span>
        </div>
      </div>

      <div className="absolute bottom-8 right-8 z-30">
        <button
          onClick={() => setIsNotebookOpen(true)}
          className="group bg-[#5c4033] text-[#efe5cd] p-4 rounded-full shadow-xl hover:bg-[#4a332a] transition-all hover:scale-110 active:scale-95 flex items-center gap-2 border-2 border-[#8b4513]"
        >
          <BookOpen size={24} />
          <span className="font-pixel text-xs hidden sm:block">걱정 공책 ({savedItems.length})</span>
          {savedItems.length > 0 && (
            <span className="absolute -top-2 -right-2 bg-red-500 text-white text-[10px] font-pixel w-6 h-6 rounded-full flex items-center justify-center shadow-md animate-bounce">
              {savedItems.length}
            </span>
          )}
        </button>
      </div>

      <Printer
        worryInput={worryInput}
        setWorryInput={setWorryInput}
        onPrint={handlePrint}
        status={processStatus}
      />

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