$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$work=Join-Path $root 'AI\experiments\pipeline_presentation'
$renders=Join-Path $work '.retrieval-review'
New-Item -ItemType Directory -Force -Path $renders | Out-Null
# Reuse the typography and native PowerPoint helpers of the preceding diagram.
$helper=Get-Content (Join-Path $work 'edit_metadata.ps1') -Raw -Encoding UTF8
$start=$helper.IndexOf('function Color(')
$end=$helper.IndexOf("`ntry{")
& ([scriptblock]::Create($helper.Substring($start,$end-$start)))
# Functions declared in the child scope must be loaded into this script scope.
. ([scriptblock]::Create($helper.Substring($start,$end-$start)))
$script:font='프리젠테이션 5 Medium'
function Circle($label,$x,$y){
 $s=$script:slide.Shapes.AddShape(9,$x,$y,94,94);$s.Fill.ForeColor.RGB=(Color 'FFFFFF');$s.Line.ForeColor.RGB=(Color '111111');$s.Line.Weight=2
 Text $label ($x+5) ($y+25) 84 48 16.5 '111111' $true $true | Out-Null
}
function Module($label,$x,$y,$w=176){
 Box $x $y $w 64 '000000' | Out-Null
 Text $label ($x+6) ($y+12) ($w-12) 48 16.5 'FFFFFF' $true $true | Out-Null
}
function Example($label,$body,$x,$y,$w,$h=68){
 Text $label $x ($y-23) $w 22 12.75 '555555' | Out-Null
 Box $x $y $w $h '535353' | Out-Null
 Text $body ($x+9) ($y+8) ($w-18) ($h-10) 13.5 'FFFFFF' | Out-Null
}
$app=New-Object -ComObject PowerPoint.Application
$deck=$app.Presentations.Open((Join-Path $root 'AI\Comfortforu_Metadata_Search_Examples.pptx'),-1,0,0)
try{
 $script:slide=$deck.Slides.Item(1).Duplicate().Item(1)
 for($i=$slide.Shapes.Count;$i -ge 1;$i--){$slide.Shapes.Item($i).Delete()}
 Text 'Retrieval 설계: 가상 Worry와 명언의 사전 연결' 34 19 1120 44 28.5 '111111' $true | Out-Null
 Text '[문제] 메타데이터 유사도만으로 후보 축소가 어려움' 34 76 565 25 17.25 '111111' $true | Out-Null
 Text "라벨 선택 오류가 있고, 프롬프트를 복잡하게 만들면`n처리 지연과 출력 형식 오류가 늘어나는 문제가 있었습니다." 34 106 560 54 16.5 | Out-Null
 Text '[Solution] 검색할 걱정과 적절한 명언 연결을 사전 구축' 622 76 544 25 17.25 '111111' $true | Out-Null
 Text "가상 걱정의 품질과 걱정–명언 쌍의 적합성을 나눠 검토합니다.`n승인한 연결을 저장해 실제 요청의 후보 선정에 활용합니다." 622 106 544 54 16.5 | Out-Null
 Text '1. 가상 Worry 생성과 품질 검증' 34 177 660 25 17.25 '111111' $true | Out-Null
 Line 205 254 261 254 '111111' $true | Out-Null
 Line 355 254 474 254 '111111' $true | Out-Null
 Line 568 254 688 254 '111111' $true | Out-Null
 Line 782 254 920 254 '111111' $true | Out-Null
 Module "Nemotron Persona`n상황 라벨 주입" 34 222 171
 Circle "Worry 생성`nLLM" 261 207
 Circle "품질 Judge`nLLM" 474 207
 Circle "메타 추출`nLLM" 688 207
 Module "수락된 Worry`n원문 + 메타데이터" 920 222 244
 Text '다양한 인물 × 상황' 34 311 178 20 12.75 '555555' | Out-Null
 Text "예: 취업 준비 중인 인물`n상황: 실패/미달" 34 334 183 43 13.5 '555555' | Out-Null
 Text '생성 원문 예시' 257 311 197 20 12.75 '555555' | Out-Null
 Text "면접에 떨어진 뒤`n다시 지원하기 두려워요." 257 334 207 43 13.5 '555555' | Out-Null
 Text "품질 수락 후에만`n메타 추출로 진행" 479 323 181 47 13.5 '555555' | Out-Null
 Text "summary: 실패 후 재도전 불안`nSituation: 실패/미달" 690 323 230 47 13.5 '555555' | Out-Null
 Text "Worry ID: W01`n원문·상황 요약·라벨 보관" 934 323 232 47 13.5 '555555' | Out-Null
 Text '2. 적합한 Quote 연결과 검색 인덱스 구축' 34 395 760 25 17.25 '111111' $true | Out-Null
 Line 205 472 261 472 '111111' $true | Out-Null
 Line 355 472 440 472 '111111' $true | Out-Null
 Line 613 472 688 472 '111111' $true | Out-Null
 Line 782 472 920 472 '111111' $true | Out-Null
 Module "Worry + Quote 메타`n명언 후보 넓게 선정" 34 440 171
 Circle "쌍별 Judge`nLLM" 261 425
 Module "승인 Quote ID`nWorry에 연결" 440 440 173
 Circle "검색 임베딩`n모델" 688 425
 Module "벡터 + ID 연결`n검색용 데이터 저장" 920 440 244
 Text "summary–case 유사도`n공통 라벨 일치도" 34 536 199 45 13.5 '555555' | Out-Null
 Text "예: W01 + Q07 적합`n명언의 문맥 적절성 검토" 257 536 205 45 13.5 '555555' | Out-Null
 Text '예: W01 → [Q07, Q12]' 461 543 217 24 13.5 '555555' | Out-Null
 Text "Worry 원문·Quote case를`n각각 벡터로 변환" 690 536 218 45 13.5 '555555' | Out-Null
 Text "W01 벡터 / Q07 case 벡터`nW01의 승인 ID 목록" 934 536 232 45 13.5 '555555' | Out-Null
 Text '임베딩은 텍스트를 벡터로 변환하는 과정이며, Worry–Quote 관계는 별도의 ID 연결로 저장합니다.' 34 612 1100 26 16.5 '111111' $true | Out-Null
 Text '입출력·ID·판정은 설명용 가상 예시. 회색 글씨는 단계별 예시이며 실제 측정 결과가 아닙니다.' 34 652 1070 18 12 '555555' | Out-Null
 Text '02' 1125 637 45 33.75 25.5 | Out-Null
 $slide.NotesPage.Shapes.Placeholders.Item(2).TextFrame.TextRange.Text='사용자가 제공한 Retrieval 설계 문제와 Solution을 바탕으로 한 과정 설명. 품질 Judge와 Worry–Quote 적절성 Judge를 구분했다. 생성 목표는 상황 라벨이며 Emotion 등은 생성 후 독립 추출한다. 후보는 summary-case 임베딩 유사도와 공통 라벨로 넓게 선정하며 적합한 Quote ID를 Worry에 연결한다. 임베딩 자체가 연결 관계를 포함하는 것은 아니다. 수치·모델명·최종 배포 파일보다 설계 흐름을 중심으로 구성했다. 모든 예시 문장·ID·승인 판정은 이해를 위한 가상 예시이며 성능 평가 결과가 아니다. 출처: 앞선 사용자 설명, AI/retrieve_emb/run_worry_quote_full.py, build_embeddinggemma_index.py.'
 $slide.Export((Join-Path $renders 'offline.png'),'PNG',1600,900)
 $script:slide=$deck.Slides.Item(2).Duplicate().Item(1)
 for($i=$slide.Shapes.Count;$i -ge 1;$i--){$slide.Shapes.Item($i).Delete()}
 Text 'Retrieval 설계: 유사 Worry를 통한 명언 추천' 34 19 1120 44 28.5 '111111' $true | Out-Null
 Text '입력 걱정과 의미가 가까운 저장 Worry 검색' 34 78 562 25 17.25 '111111' $true | Out-Null
 Text "사용자 걱정을 분석하고 원문과 상황 요약을 벡터로 변환합니다.`n저장된 가상 Worry 중 원문 의미가 가까운 항목을 찾습니다." 34 108 563 61 16.5 | Out-Null
 Text '사전 승인한 명언을 모아 최종 순위 결정' 622 78 544 25 17.25 '111111' $true | Out-Null
 Text "유사 Worry에 연결된 Quote를 후보로 모으고 중복을 제거합니다.`n유사도·투표·공통 라벨을 반영해 추천할 명언을 정합니다." 622 108 544 61 16.5 | Out-Null
 Text '실제 요청 시 처리 흐름' 34 196 600 25 17.25 '111111' $true | Out-Null
 Line 147 291 196 291 '111111' $true | Out-Null
 Line 290 291 391 291 '111111' $true | Out-Null
 Line 485 291 558 291 '111111' $true | Out-Null
 Line 723 291 758 291 '111111' $true | Out-Null
 Line 923 291 963 291 '111111' $true | Out-Null
 Text "사용자 입력`nWorry" 34 266 113 59 18 '111111' $true $true | Out-Null
 Circle "메타 추출`nSLM" 196 244
 Circle "입력 임베딩`n모델" 391 244
 Module "유사 Worry`n검색" 558 259 165
 Module "승인 Quote 수집`n중복 제거" 758 259 165
 Module "최종 재랭킹`n추천·반환" 963 259 203
 Example '입력 원문 예시' "탈락하고 나니`n또 지원했다가`n실패할까 겁나요." 34 391 162 86
 Example '추출 결과 예시' "summary:`n실패 후 재도전 불안`n상황: 실패/미달" 220 391 173 86
 Text "원문 벡터: 유사 걱정 검색`nsummary 벡터: Quote case 비교" 400 353 323 39 12.75 '555555' | Out-Null
 Example '유사 Worry 예시' "W01: 면접 후 지원 불안`nW08: 재도전 실패 걱정" 421 413 301 64
 Example '연결 ID 예시' "W01 → Q07, Q12`nW08 → Q07, Q21`n합집합: Q07, Q12, Q21" 758 391 185 86
 Example '추천 출력 예시' "1순위: Q07`n한 번의 실패가`n가능성의 끝은 아니다." 963 391 203 86
 Line 641 323 641 346 '689EFF' | Out-Null
 Line 845 323 845 359 '689EFF' | Out-Null
 Line 1065 323 1065 359 '689EFF' | Out-Null
 Text '유사한 걱정을 통해 사전 검증한 콘텐츠 후보 확보' 34 529 725 25 17.25 '111111' $true | Out-Null
 Text "걱정과 명언을 직접 비교하는 대신, 유사한 걱정의 승인 연결을 활용합니다.`n예시의 Q07은 두 Worry에 연결되어 후보로 모이며, 실제 순위는 전체 점수로 결정합니다." 34 560 1126 61 16.5 | Out-Null
 Text '최종 점수: 원문·case 유사도 + 투표 + 라벨 일치. 입력마다 쌍별 Judge를 다시 실행하지 않습니다.' 34 620 1100 25 14.25 '555555' | Out-Null
 Text '명언 문구·ID·순위는 설명용 가상 예시이며 실제 모델 실행이나 성능 평가 결과가 아닙니다.' 34 652 1070 18 12 '555555' | Out-Null
 Text '03' 1125 637 45 33.75 25.5 | Out-Null
 $slide.NotesPage.Shapes.Placeholders.Item(2).TextFrame.TextRange.Text='사전 가상 Worry와 승인 Quote 연결을 활용하는 온라인 검색 흐름. 입력 원문과 summary를 각각 query 임베딩한다. 원문 벡터로 유사 Worry를 검색하고 해당 Worry들의 safe_quote_ids를 합집합으로 모은다. 원문 최대 유사도, 입력 summary와 Quote case 유사도, 지지 Worry 수, 공통 라벨로 재랭킹한다. Quote를 Worry 벡터 안에 삽입하는 구조가 아니다. Q07의 반복 연결 예시는 투표 원리 설명이며 그것만으로 추천 1위가 확정된다는 뜻은 아니다. 모든 원문·명언·ID·순위는 가상 예시. 실제 정확도·처리속도의 개선 수치를 주장하지 않음. 출처: 사용자 설명, AI/retrieve/final_pipeline.py, rerank.py.'
 $slide.Export((Join-Path $renders 'online.png'),'PNG',1600,900)
 $output=Join-Path $root 'AI\Comfortforu_Retrieval_Process_Examples.pptx'
 $deck.SaveAs($output,24)
 $warnings=@()
 foreach($index in @(2,3)){foreach($shape in $deck.Slides.Item($index).Shapes){if($shape.HasTextFrame -eq -1 -and $shape.TextFrame.HasText -eq -1){if($shape.TextFrame.TextRange.BoundHeight -gt $shape.Height+2){$warnings+="Slide ${index}: $($shape.TextFrame.TextRange.Text)"}}}}
 Write-Output "Saved $output; slides=$($deck.Slides.Count); overflow=$($warnings.Count)"
 $warnings | Write-Output
}finally{$deck.Close();[Runtime.InteropServices.Marshal]::ReleaseComObject($deck)|Out-Null;[Runtime.InteropServices.Marshal]::ReleaseComObject($app)|Out-Null}
