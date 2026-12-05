$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$work=Join-Path $root 'AI\experiments\pipeline_presentation'
$renders=Join-Path $work '.selection-review'
New-Item -ItemType Directory -Force -Path $renders | Out-Null
$helper=Get-Content (Join-Path $work 'edit_metadata.ps1') -Raw -Encoding UTF8
$start=$helper.IndexOf('function Color(');$end=$helper.IndexOf("`ntry{")
. ([scriptblock]::Create($helper.Substring($start,$end-$start)))
$script:font='프리젠테이션 5 Medium'
$app=New-Object -ComObject PowerPoint.Application
$deck=$app.Presentations.Open((Join-Path $root 'AI\Comfortforu_Retrieval_Process_Examples.pptx'),-1,0,0)
try{
 $script:slide=$deck.Slides.Item(3).Duplicate().Item(1)
 for($i=$slide.Shapes.Count;$i -ge 1;$i--){$slide.Shapes.Item($i).Delete()}
 Text '최종 명언 선택과 위로 생성: 검색 순위의 재판단' 34 19 1120 44 28.5 '111111' $true | Out-Null
 Text '[문제] 검색 1순위가 가장 적절한 위로는 아님' 34 77 558 25 17.25 '111111' $true | Out-Null
 Text "의미가 비슷해도 재촉이나 훈계로 느껴질 수 있습니다.`n사용자의 현재 감정에 맞는 후보인지 다시 판단해야 합니다." 34 106 558 60 16.5 | Out-Null
 Text '[Solution] 적합한 후보를 재정렬하고 1순위로 응답' 622 77 544 25 17.25 '111111' $true | Out-Null
 Text "입력 걱정과 명언 후보를 함께 LLM에 전달합니다.`n부적합한 후보를 제외하고 최종 1순위에 기반한 위로를 만듭니다." 622 106 544 60 16.5 | Out-Null
 Text '입력 걱정 예시' 34 179 176 25 14.25 '555555' | Out-Null
 Text '“면접에 또 떨어졌어요. 바로 다시 도전하라는 말보다, 지금은 제 마음을 이해받고 싶어요.”' 34 208 1128 31 18 '111111' $true | Out-Null
 # Native connectors stay behind the text and explain the two inputs to the model.
 Line 359 348 423 348 '111111' $true | Out-Null
 Line 533 348 587 348 '111111' $true | Out-Null
 Line 845 348 903 348 '111111' $true | Out-Null
 Line 478 240 478 289 '689EFF' $true | Out-Null
 Text '검색 후보 3개 예시 (실제 입력은 1~5개)' 34 266 350 25 14.25 '555555' | Out-Null
 Box 34 301 325 61 '535353' | Out-Null
 Text "검색 1위 · index 0`n넘어져도 곧바로 다시 달려라." 45 310 303 47 15 'FFFFFF' | Out-Null
 Box 34 374 325 78 '535353' | Out-Null
 Text "검색 2위 · index 1`n한 번의 실패가`n당신의 가치를 결정하지는 않는다." 45 383 303 67 15 'FFFFFF' | Out-Null
 Box 34 464 325 61 '535353' | Out-Null
 Text "검색 3위 · index 2`n가까운 사람에게 먼저 손을 내밀어라." 45 473 303 47 15 'FFFFFF' | Out-Null
 $circle=$slide.Shapes.AddShape(9,423,293,110,110)
 $circle.Fill.ForeColor.RGB=(Color 'FFFFFF');$circle.Line.ForeColor.RGB=(Color '111111');$circle.Line.Weight=2
 Text "최종 선택·생성`nLLM" 430 322 96 52 16.5 '111111' $true $true | Out-Null
 Text "상황·감정 대조`n부적합 후보 제외`n적합한 순서 정렬" 407 429 158 78 14.25 '555555' $false $true | Out-Null
 Text '재판단 예시' 587 266 258 25 14.25 '555555' | Out-Null
 Box 587 301 258 92 '000000' | Out-Null
 Text "최종 rank 1 = index 1`n검색 2위 명언 선택`n실패와 자기 가치를 분리" 599 313 234 72 15.75 'FFFFFF' $true | Out-Null
 Text "index 0 제외: 즉시 재도전 요구`nindex 2 제외: 관계 조언은 맥락 불일치" 587 411 272 54 13.5 '555555' | Out-Null
 Text '구조화한 선택 결과 예시' 587 495 258 22 12.75 '555555' | Out-Null
 Text 'selected_quotes: [{quote_index: 1, rank: 1}]' 587 522 293 43 13.5 '111111' | Out-Null
 Text '사용자에게 전달할 내용 예시' 903 266 263 25 14.25 '555555' | Out-Null
 Box 903 301 263 255 '535353' | Out-Null
 Text '선택 명언 원문 (저장 데이터)' 915 312 239 22 12.75 'FFFFFF' $true | Out-Null
 Text "한 번의 실패가`n당신의 가치를 결정하지는 않는다." 915 341 239 47 15 'FFFFFF' | Out-Null
 Text 'comfort (LLM 생성)' 915 402 239 22 12.75 'FFFFFF' $true | Out-Null
 Text "또 탈락해서 마음이 많이 무거우시겠어요.`n이번 결과 하나로 당신의 가치까지 판단하지 않아도 괜찮아요.`n지금 당장 다시 도전하라고 재촉하지 않을게요." 915 429 239 120 14.25 'FFFFFF' | Out-Null
 Text '1순위 명언만을 기반으로 위로 작성' 34 579 550 25 17.25 '111111' $true | Out-Null
 Text '다른 후보 내용을 섞지 않도록 지시하며, 원문 직접 인용은 강제하지 않습니다.' 34 610 710 25 15 '111111' | Out-Null
 Text '코드 검증: 인덱스 범위·중복·연속 순위·빈 응답' 760 587 406 24 13.5 '555555' | Out-Null
 Text '현재는 최소 1개 선택. 전부 제외하는 응답은 허용하지 않습니다.' 760 614 406 28 12.75 '555555' | Out-Null
 Text '걱정·명언·판단·응답은 설명용 가상 예시입니다. 제외 이유는 설명 주석이며 실제 반환 JSON 필드가 아닙니다.' 34 653 1073 18 11.5 '555555' | Out-Null
 Text '04' 1125 642 45 30 25.5 | Out-Null
 $slide.NotesPage.Shapes.Placeholders.Item(2).TextFrame.TextRange.Text='출처: comfortforu_kotlin/app/src/main/java/com/comfortforu/data/retrieval/RecommendPrompt.kt 및 LlmQuoteComfortSelector.kt. 입력은 사용자 원문과 후보 1~5개의 명언 텍스트. 프롬프트는 적절한 후보만 고르고 재정렬하며 rank 1만 기반으로 2~4문장 위로를 생성하도록 지시. 최소 한 개를 반드시 선택하므로 all-reject는 불가. 출력 JSON은 selected_quotes[{quote_index,rank}]와 comfort. 제외 사유와 선택 사유는 이 슬라이드의 설명 주석이며 실제 API가 반환하는 필드가 아니다. quote_index는 0부터, rank는 1부터. 코드에서 범위와 중복, 연속 순위, 비어 있지 않은 comfort를 검증하지만 의미 적합성이나 rank1만 활용했는지를 코드로 검증하지 않는다. 명언 원문과 출처는 저장된 후보 레코드에서 가져오며 생성한 comfort에 원문을 그대로 인용하도록 강제하지 않는다. 후보·원문·순위·응답 예시는 가상이며 실행 결과나 품질 측정치가 아니다. 이전 7개 슬라이드는 보존하고 4번째 위치에 추가했다.'
 $notes=$slide.NotesPage.Shapes.Placeholders.Item(2).TextFrame.TextRange
 $notes.Text=$notes.Text.Replace('이전 7개 슬라이드는 보존하고','이전 슬라이드는 보존하고')
 $output=Join-Path $root 'AI\Comfortforu_Final_Selection_Examples.pptx'
 $deck.SaveAs($output,24)
 $slide.Export((Join-Path $renders 'selection.png'),'PNG',1600,900)
 $issues=@()
 foreach($s in $slide.Shapes){if($s.HasTextFrame -eq -1 -and $s.TextFrame.HasText -eq -1){if($s.TextFrame.TextRange.BoundHeight -gt $s.Height+2){$issues+=$s.TextFrame.TextRange.Text}}}
 Write-Output "Saved $output; slides=$($deck.Slides.Count); overflow=$($issues.Count)"
 $issues | Write-Output
}finally{$deck.Close();[Runtime.InteropServices.Marshal]::ReleaseComObject($deck)|Out-Null;[Runtime.InteropServices.Marshal]::ReleaseComObject($app)|Out-Null}
