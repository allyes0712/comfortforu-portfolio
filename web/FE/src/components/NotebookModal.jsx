import React from 'react';
import { BookOpen, X, Stamp } from 'lucide-react';

const NotebookModal = ({ isOpen, onClose, savedItems }) => {
    if (!isOpen) return null;

    return (
        <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4 backdrop-blur-sm animate-fade-in">
            <div className="bg-[#f5f5dc] w-full max-w-2xl h-[80vh] rounded-r-2xl rounded-l-md shadow-2xl flex flex-col relative overflow-hidden border-l-[12px] border-l-[#5c4033] border-y-4 border-y-[#d2b48c] border-r-4 border-r-[#d2b48c]">
                <div className="absolute top-0 left-8 w-4 h-24 bg-red-800 shadow-md rounded-b-full z-20"></div>

                <div className="p-6 border-b border-[#d3c4a9] flex justify-between items-center bg-[#efe5cd]">
                    <div>
                        <h2 className="text-2xl font-pixel text-[#5c4033] font-serif flex items-center gap-2">
                            <BookOpen className="text-[#8b4513]" /> 걱정 공책
                        </h2>
                        <p className="text-xs text-[#8b4513] mt-1">마음에 들어서 도장을 찍어둔 영수증 모음집</p>
                    </div>
                    <button onClick={onClose} className="p-2 hover:bg-[#d3c4a9] rounded-full transition-colors">
                        <X className="text-[#5c4033]" />
                    </button>
                </div>

                <div className="flex-1 overflow-y-auto p-6 font-pixel">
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
                                    <div className="absolute -top-3 left-1/2 transform -translate-x-1/2 w-24 h-6 bg-yellow-200/50 rotate-2"></div>

                                    <div className="flex justify-between text-[10px] text-gray-400 mb-2">
                                        <span>{item.date}</span>
                                        <span className="text-red-500 font-pixel">♥ SCRAPPED</span>
                                    </div>
                                    <div className="border-b border-dashed border-gray-200 mb-2"></div>
                                    <p className="text-xs font-pixel mb-2 text-gray-800">{item.worry}</p>
                                    <p className="text-xs text-gray-600 bg-gray-50 p-2 rounded italic">"{item.advice.text}"</p>
                                    <div className="mt-2 text-right text-[10px] text-gray-500">- {item.advice.author} -</div>
                                    <div className="mt-2 text-[10px] text-blue-600 font-pixel text-right">재구매(조회) {item.purchaseCount}회</div>
                                </div>
                            ))}
                        </div>
                    )}
                </div>
            </div>
        </div>
    );
};

export default NotebookModal;
