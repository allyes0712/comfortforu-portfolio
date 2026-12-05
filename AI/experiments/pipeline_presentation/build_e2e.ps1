$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$work=Join-Path $root 'AI\experiments\pipeline_presentation'
$renders=Join-Path $work '.e2e-review'
New-Item -ItemType Directory -Force -Path $renders | Out-Null
$helper=Get-Content (Join-Path $work 'edit_metadata.ps1') -Raw -Encoding UTF8
$start=$helper.IndexOf('function Color(');$end=$helper.IndexOf("`ntry{")
. ([scriptblock]::Create($helper.Substring($start,$end-$start)))
$script:font='프리젠테이션 5 Medium'
$app=New-Object -ComObject PowerPoint.Application
$source=(Get-ChildItem -LiteralPath (Join-Path $root 'AI') -Filter 'WalkMate*.pptx').FullName
$deck=$app.Presentations.Open($source,-1,0,0)
try{
 $script:slide=$deck.Slides.Item(2)
 for($i=$slide.Shapes.Count;$i -ge 1;$i--){$slide.Shapes.Item($i).Delete()}
 Text '걱정 입력부터 명언 선택·위로까지: E2E 추천 흐름' 34 19 1128 44 28.5 '111111' $true | Out-Null
 Text '유사한 걱정의 승인 명언을 검색 후보로 활용' 34 82 552 25 17.25 '111111' $true | Out-Null
 Text "입력과 닮은 걱정을 찾고, 사전에 연결한 명언을 모읍니다.`n유사도·지지 횟수·라벨을 반영해 최종 검토 후보를 좁힙니다." 34 112 552 64 16.5 | Out-Null
 Text 'LLM이 사용자 맥락에 맞게 다시 선택' 622 82 544 25 17.25 '111111' $true | Out-Null
 Text "검색 순위를 그대로 따르지 않고 적합한 명언을 재정렬합니다.`n최종 첫 명언만을 기반으로 사용자에게 건넬 위로를 만듭니다." 622 112 544 64 16.5 | Out-Null
 $centers=@(128,364,600,836,1072)
 $labels=@("사용자 입력`n분석·임베딩","유사 Worry`n검색","연결 Quote 수집`n후보 랭킹","LLM-as-`nreranker","최종 명언`n위로 응답")
 for($i=0;$i -lt 4;$i++){
  $r=94;$l=94
  if($i -eq 3){$r=55}
  if($i+1 -eq 3){$l=55}
  Line ($centers[$i]+$r) 295 ($centers[$i+1]-$l) 295 '111111' $true | Out-Null
 }
 for($i=0;$i -lt 5;$i++){
  $cx=$centers[$i];$x=$cx-94
  if($i -eq 3){
   $circle=$slide.Shapes.AddShape(9,($cx-55),240,110,110)
   $circle.Fill.ForeColor.RGB=(Color 'FFFFFF');$circle.Line.ForeColor.RGB=(Color '111111');$circle.Line.Weight=2
   Text $labels[$i] ($cx-50) 270 100 53 16.5 '111111' $true $true | Out-Null
  }else{
   Box $x 261 188 68 '000000' | Out-Null
   Text $labels[$i] ($x+7) 275 174 51 17.25 'FFFFFF' $true $true | Out-Null
  }
  Line $cx 352 $cx 374 '689EFF' | Out-Null
 }
 # A separate input connector makes the reranker's access to the original Worry explicit.
 Line 128 260 128 213 '689EFF' | Out-Null
 Line 128 213 836 213 '689EFF' | Out-Null
 Line 836 213 836 239 '689EFF' $true | Out-Null
 Text '사용자 원문도 최종 선택 모델에 함께 전달' 326 189 419 23 13.5 '555555' $false $true | Out-Null
 $captions=@('입력 걱정 예시','검색된 걱정 예시','검색 후보 순서 예시','재판단 예시','최종 전달 예시')
 $examples=@(
 "면접에 또 떨어졌어요.`n지금은 다시 도전하라는`n말보다 제 마음을`n이해받고 싶어요.",
 "면접 후 자신감을 잃고`n다시 지원하기 두려운 걱정`n`n실패가 반복될까 봐`n재도전을 망설이는 걱정",
 "첫째: 곧바로 다시 달려라.`n`n둘째: 한 번의 실패가`n당신의 가치를 정하지 않는다.`n`n중복 명언은 하나로 합칩니다.",
 "즉시 재도전을 요구하는`n첫 후보는 제외합니다.`n`n자기 가치를 지지하는`n두 번째 후보를`n최종 첫 명언으로 선택합니다.",
 "선택 명언`n한 번의 실패가 당신의`n가치를 정하지 않는다.`n`n위로`n또 탈락해서 마음이 무겁겠어요.`n이번 결과로 자신의 가치까지`n판단하지 않아도 괜찮아요."
 )
 for($i=0;$i -lt 5;$i++){
  $x=$centers[$i]-94
  Text $captions[$i] $x 388 188 24 13.5 '555555' | Out-Null
  Box $x 420 188 166 '535353' | Out-Null
  Text $examples[$i] ($x+9) 431 170 151 13.5 'FFFFFF' | Out-Null
 }
 Text '사전 준비: 걱정·명언 텍스트의 임베딩 + 적합성 검토를 통과한 걱정–명언 연결' 34 607 1090 26 16.5 '111111' $true | Out-Null
 Text '명언은 걱정 벡터 안에 들어가는 것이 아니라 별도로 연결됩니다. 문장·후보 순위·응답은 설명용 가상 예시입니다.' 34 646 1100 21 12 '555555' | Out-Null
 $slide.NotesPage.Shapes.Placeholders.Item(2).TextFrame.TextRange.Text='사용자가 요청한 input-유사 worry 검색-연결 quote 랭킹-llm-as-reranker의 한 장 E2E 도식. 입력 원문과 summary를 임베딩하고 원문 기준 유사 Worry를 검색한다. 해당 Worry들의 사전 Judge 승인 Quote를 합집합으로 수집한다. 원문 유사도, summary-quote case 유사도, 지지 Worry 수, 공통 라벨로 후보를 좁힌다. 최종 선택 LLM은 사용자 원문과 최대 5개 명언 후보를 받아 부적합한 명언을 제외하고 재정렬하며 첫 명언만 기반으로 위로를 작성한다. 명언 원문은 저장 레코드에서 가져오고 comfort는 모델 생성이다. 직접 인용을 comfort 안에 강제하지 않는다. 최소 1개 선택이므로 모든 후보를 제외하는 경로는 없다. 형식 검증과 의미적 정확성 보장은 다르다. 예시는 모두 가상이며 코드나 ID 대신 자연어를 사용했다. 출처: AI/retrieve/final_pipeline.py, rerank.py, comfortforu_kotlin/app/src/main/java/com/comfortforu/data/retrieval/RecommendPrompt.kt, LlmQuoteComfortSelector.kt.'
 $deck.Slides.Item(3).Delete();$deck.Slides.Item(1).Delete()
 $output=Join-Path $root 'AI\Comfortforu_E2E_Process.pptx'
 $deck.SaveAs($output,24)
 $deck.Slides.Item(1).Export((Join-Path $renders 'e2e.png'),'PNG',1600,900)
 $issues=@()
 foreach($s in $deck.Slides.Item(1).Shapes){if($s.HasTextFrame -eq -1 -and $s.TextFrame.HasText -eq -1){if($s.TextFrame.TextRange.BoundHeight -gt $s.Height+2){$issues+=$s.TextFrame.TextRange.Text}}}
 Write-Output "Saved $output; slides=$($deck.Slides.Count); overflow=$($issues.Count)"
 $issues | Write-Output
}finally{$deck.Close();[Runtime.InteropServices.Marshal]::ReleaseComObject($deck)|Out-Null;[Runtime.InteropServices.Marshal]::ReleaseComObject($app)|Out-Null}
