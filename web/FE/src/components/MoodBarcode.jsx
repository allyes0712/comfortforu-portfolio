import React, { memo } from 'react';
import { categorizedAdvice } from '../data/data'; // 1단계에서 만든 데이터 가져오기

// 색상 팔레트
const moodColors = {
    positive: ['#FF9A9E', '#FECFEF', '#FFB6C1', '#FF69B4', '#FF1493'],
    negative: ['#85BB65', '#E6D99D', '#F0E68C', '#DAA520', '#556B2F'],
    neutral: ['#A1C4FD', '#C2E9FB', '#4682B4', '#5F9EA0', '#87CEEB'],
    default: ['#D3D3D3', '#A9A9A9', '#808080', '#696969', '#000000']
};

// 헬퍼 함수
const getCategoryByKeyword = (keyword) => {
    for (const [category, data] of Object.entries(categorizedAdvice)) {
        if (data.keywords.includes(keyword)) return category;
    }
    return 'default';
};

const MoodBarcode = memo(({ keyword, id }) => {
    const category = getCategoryByKeyword(keyword);
    const palette = moodColors[category] || moodColors.default;

    const generatePattern = () => {
        const bars = [];
        const numBars = 24;

        for (let i = 0; i < numBars; i++) {
            const randomVal = (id + i * 1234) % 100;
            const colorIndex = randomVal % palette.length;
            const height = 40 + (randomVal % 60);
            const width = 3 + (randomVal % 5);

            bars.push(
                <div
                    key={i}
                    style={{
                        backgroundColor: palette[colorIndex],
                        height: `${height}%`,
                        width: `${width}px`,
                        opacity: 0.8,
                        borderRadius: '2px'
                    }}
                    className="mx-[1px]"
                />
            );
        }
        return bars;
    };

    return (
        <div className="flex flex-col items-center justify-center mt-2">
            <div className="h-12 flex items-end justify-center overflow-hidden w-full px-4 gap-[1px]">
                {generatePattern()}
            </div>
            <div className="flex justify-between w-full px-6 mt-1">
                <span className="text-[8px] text-gray-400 font-mono tracking-widest uppercase">
                    MOOD: {category.toUpperCase()}
                </span>
                <span className="text-[8px] text-gray-400 font-mono">
                    {id}
                </span>
            </div>
        </div>
    );
});

export default MoodBarcode;
