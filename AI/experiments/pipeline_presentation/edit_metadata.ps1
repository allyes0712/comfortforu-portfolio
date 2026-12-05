$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$source=Join-Path $root 'AI\Comfortforu_AI_App_Process.pptx'
$output=Join-Path $root 'AI\Comfortforu_Metadata_Search_Examples.pptx'
$renders=Join-Path $root 'AI\experiments\pipeline_presentation\.metadata-review'
New-Item -ItemType Directory -Force -Path $renders | Out-Null
$app=New-Object -ComObject PowerPoint.Application
$deck=$app.Presentations.Open($source,-1,0,0)
function Color($hex){return [Convert]::ToInt32($hex.Substring(0,2),16)+256*[Convert]::ToInt32($hex.Substring(2,2),16)+65536*[Convert]::ToInt32($hex.Substring(4,2),16)}
function Text($value,$x,$y,$w,$h,$size=16.5,$color='111111',$bold=$false,$center=$false){
 $s=$script:slide.Shapes.AddTextbox(1,$x,$y,$w,$h)
 $s.TextFrame.MarginLeft=0;$s.TextFrame.MarginRight=0;$s.TextFrame.MarginTop=0;$s.TextFrame.MarginBottom=0
 $s.TextFrame.WordWrap=-1
 $r=$s.TextFrame.TextRange;$r.Text=$value.Replace("`n","`r")
 $r.Font.Name=$script:font;$r.Font.NameFarEast=$script:font;$r.Font.Size=[single]$size;$r.Font.Color.RGB=(Color $color)
 $r.Font.Bold=([int]$bold * -1)
 if($center){$r.ParagraphFormat.Alignment=2}
 return $s
}
function Box($x,$y,$w,$h,$color){
 $s=$script:slide.Shapes.AddShape(1,$x,$y,$w,$h);$s.Fill.ForeColor.RGB=(Color $color);$s.Line.Visible=0;return $s
}
function Line($x1,$y1,$x2,$y2,$color='111111',$arrow=$false){
 $s=$script:slide.Shapes.AddLine($x1,$y1,$x2,$y2);$s.Line.ForeColor.RGB=(Color $color);$s.Line.Weight=1.3
 if($arrow){$s.Line.EndArrowheadStyle=3};return $s
}
function Model($x,$y){
 $s=$script:slide.Shapes.AddShape(9,$x,$y,100,100);$s.Fill.ForeColor.RGB=(Color 'FFFFFF');$s.Line.ForeColor.RGB=(Color '111111');$s.Line.Weight=2
 Text "SLM`n메타 추출" ($x+7) ($y+28) 86 49 16.5 '111111' $true $true | Out-Null
}
try{
 $script:slide=$deck.Slides.Item(1)
 $script:font='프리젠테이션 5 Medium'
 $slide.Export((Join-Path $renders 'before.png'),'PNG',1600,900)
 for($i=$slide.Shapes.Count;$i -ge 1;$i--){$slide.Shapes.Item($i).Delete()}
 Text '메타 데이터 설계와 유사도 기반 검색 구축' 34 19 1100 44 28.5 '111111' $true | Out-Null
 Text '[문제] 전체 조회의 한계와 원문 사이의 의미 차이' 34 78 552 25 17.25 '111111' $true | Out-Null
 Text "SLM에 저장 콘텐츠 전체를 문맥으로 넣기 어렵습니다.`n사용자 발화와 명언 원문은 직접 임베딩만으로 비교하기 어렵습니다." 34 107 552 67 | Out-Null
 Text '[Solution] 공통 필드와 상황 서술로 비교 기준 설계' 622 78 544 25 17.25 '111111' $true | Out-Null
 Text "양쪽에 적용할 메타데이터와 SLM 추출 프롬프트를 설계합니다.`n라벨에 일반화된 상황 서술을 더해 의미적 간극을 좁힙니다." 622 107 544 67 | Out-Null
 Text '공통 필드 정의' 34 190 180 25 17.25 '111111' $true | Out-Null
 Line 205 201 250 201 '689EFF' $true | Out-Null
 Text '대상별 추출 프롬프트' 267 190 218 25 17.25 '111111' $true | Out-Null
 Line 483 201 528 201 '689EFF' $true | Out-Null
 Text '비교 가능한 메타데이터' 545 190 242 25 17.25 '111111' $true | Out-Null
 Line 785 201 830 201 '689EFF' $true | Out-Null
 Text '필드 기반 검색·추천 체계' 847 190 318 25 17.25 '111111' $true | Out-Null
 # Two independently extracted representations converge only at field comparison.
 Line 126 311 181 311 | Out-Null
 Line 281 311 330 311 '111111' $true | Out-Null
 Line 126 462 181 462 | Out-Null
 Line 281 462 330 462 '111111' $true | Out-Null
 Line 653 311 714 311 | Out-Null
 Line 653 462 714 462 | Out-Null
 Line 714 311 714 462 | Out-Null
 Line 714 386 785 386 '111111' $true | Out-Null
 Line 980 386 1031 386 '111111' $true | Out-Null
 Text "Input`nWorry" 34 283 92 58 18 '111111' $true $true | Out-Null
 Text "Stored`nQuotes" 34 433 92 58 18 '111111' $true $true | Out-Null
 Text "예: 면접에 떨어져서`n다시 도전하기 두려워요." 34 351 143 50 12.5 '555555' | Out-Null
 Text "예: 한 번의 실패가`n가능성의 끝은 아니다." 34 495 143 49 12.5 '555555' | Out-Null
 Model 181 261
 Model 181 412
 Text '사용자의 현재 상태 추출' 330 243 324 24 14.25 '555555' | Out-Null
 Box 330 276 323 109 '535353' | Out-Null
 Text '분류 필드 + 상황 서술 (summary)' 342 286 299 25 15 'FFFFFF' $true | Out-Null
 Text "예: Situation = 실패/미달`n실패 후 재도전을 망설이며`n앞으로의 가능성을 의심하는 상태." 342 318 299 64 13.5 'FFFFFF' | Out-Null
 Text '콘텐츠가 필요한 사람의 상태 추론' 330 394 332 24 14.25 '555555' | Out-Null
 Box 330 427 323 109 '535353' | Out-Null
 Text '분류 필드 + 필요한 상황 서술 (case)' 342 437 299 25 15 'FFFFFF' $true | Out-Null
 Text "예: Situation = 실패/미달`n실패를 가능성의 끝으로 받아들여`n다시 시도할 자신감을 잃은 상태." 342 469 299 64 13.5 'FFFFFF' | Out-Null
 Box 785 346 195 80 '000000' | Out-Null
 Text "필드 기반 유사도`n비교·순위 결정" 797 364 171 50 17.25 'FFFFFF' $true $true | Out-Null
 Text "관련 명언`n추천·반환" 1038 359 124 57 18 '111111' $true $true | Out-Null
 Text "출력 예: 추천 1순위`n한 번의 실패가`n가능성의 끝은 아니다." 1027 435 156 66 12.5 '555555' | Out-Null
 Text "상황 서술의 의미 유사도`n공통 분류 필드의 일치도" 787 447 230 52 15 '555555' | Out-Null
 Line 881 426 881 439 '689EFF' | Out-Null
 Text '라벨만으로 담기 어려운 맥락을 서술 필드로 보완' 34 554 720 26 17.25 '111111' $true | Out-Null
 Text "사용자 발화와 콘텐츠를 원문 그대로 대조하지 않고, 같은 상황 관점에서 비교합니다.`nSLM은 구조화된 메타데이터를 추출하고, 검색은 해당 필드로 관련 콘텐츠를 좁힙니다." 34 584 1126 56 16.5 | Out-Null
 Text '입출력과 명언은 설명용 가상 예시이며, 실제 모델 실행 결과가 아닙니다.' 34 647 1080 20 12 '555555' | Out-Null
 Text '01' 1125 637 45 33.75 25.5 | Out-Null
 $slide.NotesPage.Shapes.Placeholders.Item(2).TextFrame.TextRange.Text='사용자가 수정한 원본 PPT 1페이지의 [문제]와 [Solution]만을 근거로 메타데이터 및 유사도 검색 설계 과정을 도식화했습니다. 전체 조회 및 전체 context 제공의 한계, 사용자 발화와 콘텐츠의 원문 임베딩 간극, 공통 메타데이터 설계, 대상별 SLM 추출 프롬프트, 일반화된 상황 서술, 필드 기반 유사도 검색과 반환의 관계를 설명합니다. 양쪽 필드 집합 전체가 동일하다는 의미는 아니며 공통 비교 가능한 필드와 상황 서술을 사용한다는 의미입니다. Worry는 관찰된 사용자 상태를 추출하고 Quote는 해당 명언이 필요한 가상 상태를 추론합니다. 구체 모델명, 생성 데이터셋, Judge, safe_quote_ids, 최종 앱 및 인덱스 구현은 의도적으로 제외했습니다. 2페이지 이후의 사용자 슬라이드는 보존했습니다.'
 $deck.SaveAs($output,24)
 $slide.Export((Join-Path $renders 'after.png'),'PNG',1600,900)
 $issues=@()
 foreach($s in $slide.Shapes){if($s.HasTextFrame -eq -1 -and $s.TextFrame.HasText -eq -1){if($s.TextFrame.TextRange.BoundHeight -gt $s.Height+2){$issues+=$s.TextFrame.TextRange.Text}}}
 Write-Output "Saved: $output; slides=$($deck.Slides.Count); overflow=$($issues.Count)"
 $issues | Write-Output
}finally{$deck.Close();[Runtime.InteropServices.Marshal]::ReleaseComObject($deck)|Out-Null;[Runtime.InteropServices.Marshal]::ReleaseComObject($app)|Out-Null}
