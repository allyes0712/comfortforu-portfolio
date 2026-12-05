import React, { useState, useEffect, useRef, memo } from 'react';
import { Stamp, Download } from 'lucide-react';
//import { ReactComponent as HeartIcon } from '../assets/heart.svg';
import html2canvas from 'html2canvas';
import MoodBarcode from './MoodBarcode';

const DraggableReceipt = memo(({ data, onMouseDown, isActive, onStamp }) => {
    const { worry, advice, date, id, x, y, zIndex, keyword, isStamped, purchaseCount } = data;
    const [hasAnimated, setHasAnimated] = useState(false);
    const receiptRef = useRef(null);
    const [isCapturing, setIsCapturing] = useState(false);

    useEffect(() => {
        const timer = setTimeout(() => {
            setHasAnimated(true);
        }, 1000);
        return () => clearTimeout(timer);
    }, []);

    const handleSaveImage = async (e) => {
        e.stopPropagation();
        if (receiptRef.current) {
            setIsCapturing(true);

            setTimeout(async () => {
                try {
                    const canvas = await html2canvas(receiptRef.current, {
                        scale: 2,
                        backgroundColor: null,
                        logging: false,
                        useCORS: true
                    });

                    const image = canvas.toDataURL("image/png");
                    const link = document.createElement('a');
                    link.href = image;
                    link.download = `마음해결소_영수증_${id}.png`;
                    link.click();
                } catch (err) {
                    console.error("이미지 저장 실패:", err);
                    alert("이미지 저장 중 오류가 발생했습니다.");
                } finally {
                    setIsCapturing(false);
                }
            }, 100);
        }
    };

    return (
        <div
            ref={receiptRef}
            onMouseDown={(e) => onMouseDown(e, id)}
            onTouchStart={(e) => onMouseDown(e, id)}
            className={`absolute w-72 bg-white p-5 font-pixel text-sm shadow-xl cursor-move select-none origin-bottom
        ${isActive ? 'shadow-2xl scale-[1.02] z-50' : 'transition-all duration-500'}
        ${!hasAnimated ? 'animate-eject-up' : ''}
      `}
            style={{
                left: x,
                top: y,
                zIndex: zIndex,
                touchAction: 'none',
                transition: isActive ? 'none' : 'transform 0.2s, box-shadow 0.2s'
            }}
        >
            {/* 도장 효과 */}
            {isStamped && (
                <div className="absolute bottom-10 right-4 z-20 pointer-events-none animate-stamp-in">
                    <div className="border-4 border-red-600 rounded-full w-24 h-24 flex items-center justify-center">
                        <div className="text-red-600 text-center">
                            {/* <HeartIcon className="w-8 h-8" /> */}
                            <span className="text-[10px] block">SAVED</span>
                            <span className="text-[10px] block">{date.split(' ')[0]}</span>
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
            <div className="mb-3 text-[10px] flex justify-between pointer-events-none">
                <span>Worry <span className="text-[8px] text-blue-500 mt-1"> #{keyword}</span></span>
                <span>{date}</span>
            </div>

            <div className="border-b-2 border-dashed border-gray-300 mb-3 pointer-events-none"></div>

            <div className="mb-3 pointer-events-none">
                <p className="text-[12px] text-gray-500 mb-1">{worry} </p>
            </div>

            <div className="border-b-2 border-dashed border-gray-300 mb-3 pointer-events-none"></div>

            <div className="mb-4 pointer-events-none">
                <p className="text-[10px] text-gray-500 mb-2 text-center">::: For You :::</p>
                <p className="text-sm text-center leading-relaxed whitespace-pre-wrap">
                    "{advice.text}"
                </p>
                <p className="text-right text-[10px] text-gray-500 mt-2">- {advice.author} -</p>
            </div>

            <div className="mb-4 pointer-events-none">
                <MoodBarcode keyword={keyword} id={id} />
            </div>

            {/* 버튼 영역 */}
            <div
                className={`mb-4 flex justify-center gap-2 transition-opacity duration-200 ${isCapturing ? 'opacity-0 pointer-events-none' : 'opacity-100'}`}
                data-html2canvas-ignore={isCapturing}
            >
                <button
                    onClick={(e) => { e.stopPropagation(); onStamp(id); }}
                    className={`group flex items-center gap-1 text-[10px] border px-3 py-1.5 rounded transition-colors shadow-sm
        ${isStamped
                            ? 'border-red-400 text-red-500 bg-red-50 hover:bg-red-100'
                            : 'border-gray-300 text-gray-600 bg-white hover:border-red-400 hover:text-red-500'
                        }
      `}
                >
                    <Stamp size={12} className={`transition-transform ${isStamped ? '' : 'group-hover:rotate-12'}`} fill={isStamped ? "currentColor" : "none"} />
                    <span>{isStamped ? '취소하기' : '스크랩'}</span>
                </button>

                <button
                    onClick={handleSaveImage}
                    className="group flex items-center gap-1 text-[10px] border border-gray-300 px-2 py-1 rounded hover:border-blue-400 hover:text-blue-500 transition-colors bg-gray-50"
                >
                    <Download size={12} className="group-hover:translate-y-0.5 transition-transform" />
                    <span>저장</span>
                </button>
            </div>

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
}, (prevProps, nextProps) => {
    return (
        prevProps.data === nextProps.data &&
        prevProps.isActive === nextProps.isActive
    );
});

export default DraggableReceipt;
