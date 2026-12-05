import React from 'react';
import { Printer as PrinterIcon, Info, Wifi, Search, CheckCircle } from 'lucide-react';

const Printer = ({ worryInput, setWorryInput, onPrint, status }) => {
    return (
        <div className="relative w-full z-20 flex justify-center items-end pb-4 pointer-events-none">
            <div className="w-full max-w-md pointer-events-auto">

                <div className="bg-gray-800 rounded-t-3xl p-6 shadow-2xl border-t-4 border-gray-700 relative">

                    <div className="absolute -top-3 left-1/2 transform -translate-x-1/2 w-3/4 h-4 bg-gray-900 rounded-full shadow-inner border border-gray-700 overflow-hidden">
                        <div className="absolute w-full h-1 bg-black top-1.5 opacity-50"></div>
                    </div>

                    <div className="bg-[#cfd8dc] p-4 rounded-lg shadow-inner border-4 border-gray-600 mt-2 relative overflow-hidden">
                        {status !== 'IDLE' && (
                            <div className="absolute inset-0 bg-green-500/10 z-0 animate-pulse pointer-events-none"></div>
                        )}

                        <form onSubmit={onPrint} className="flex flex-col gap-3 relative z-10">
                            <div className="flex justify-between items-center">
                                <label className="text-xs font-pixel text-gray-600 uppercase tracking-wider flex items-center gap-1">
                                    <Info size={12} /> 고민 입력 (Input)
                                </label>
                                <div className="flex items-center gap-1">
                                    <div className={`w-2 h-2 rounded-full transition-colors duration-300
                                  ${status === 'IDLE' ? 'bg-green-500' :
                                            status === 'CONNECTING' ? 'bg-yellow-500 animate-ping' :
                                                status === 'ANALYSING' ? 'bg-blue-500 animate-pulse' : 'bg-red-500'}`}>
                                    </div>
                                    <span className="text-[10px] font-pixel text-gray-500 w-16 text-right">
                                        {status === 'IDLE' && 'READY'}
                                        {status === 'CONNECTING' && 'CONNECTING'}
                                        {status === 'ANALYSING' && 'SEARCHING'}
                                        {status === 'PRINTING' && 'PRINTING'}
                                    </span>
                                </div>
                            </div>

                            <textarea
                                value={worryInput}
                                onChange={(e) => setWorryInput(e.target.value)}
                                placeholder="당신의 고민을 여기에..."
                                className="w-full bg-[#eef1f3] border-2 border-gray-400 p-2 rounded font-pixel text-sm focus:outline-none focus:border-blue-500 transition-colors resize-none h-16 disabled:opacity-50"
                                disabled={status !== 'IDLE'}
                                maxLength={100}
                            />

                            <button
                                type="submit"
                                disabled={status !== 'IDLE' || !worryInput.trim()}
                                className={`py-3 px-4 rounded font-pixel uppercase tracking-widest shadow-lg transform active:scale-95 transition-all flex justify-center items-center gap-2 text-sm
                              ${status !== 'IDLE' || !worryInput.trim()
                                        ? 'bg-gray-400 text-gray-200 cursor-not-allowed'
                                        : 'bg-blue-600 hover:bg-blue-500 text-white border-b-4 border-blue-800 hover:border-blue-700'}`}
                            >
                                {status === 'IDLE' ? (
                                    <>
                                        <PrinterIcon size={16} />
                                        발급하기
                                    </>
                                ) : (
                                    <>
                                        {status === 'CONNECTING' && <Wifi size={16} className="animate-pulse" />}
                                        {status === 'ANALYSING' && <Search size={16} className="animate-bounce" />}
                                        {status === 'PRINTING' && <CheckCircle size={16} />}
                                        <span className="ml-1">
                                            {status === 'CONNECTING' && "연결 중..."}
                                            {status === 'ANALYSING' && "분석 중..."}
                                            {status === 'PRINTING' && "출력 중..."}
                                        </span>
                                    </>
                                )}
                            </button>
                        </form>
                    </div>

                    <div className="mt-3 flex justify-between items-center px-2 opacity-50">
                        <div className="text-[10px] text-white font-pixel">HEART-PRINTER v3.0</div>
                        <div className="flex gap-1">
                            {[1, 2, 3, 4].map(i => <div key={i} className="w-1 h-4 bg-gray-900 rounded-sm"></div>)}
                        </div>
                    </div>

                </div>
            </div>
        </div>
    );
};

export default Printer;
