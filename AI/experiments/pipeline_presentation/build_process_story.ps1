$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$work=Join-Path $root 'AI\experiments\pipeline_presentation'
$renders=Join-Path $work '.story-review'
New-Item -ItemType Directory -Force -Path $renders | Out-Null
$helper=Get-Content (Join-Path $work 'edit_metadata.ps1') -Raw -Encoding UTF8
$start=$helper.IndexOf('function Color(');$end=$helper.IndexOf("`ntry{")
. ([scriptblock]::Create($helper.Substring($start,$end-$start)))
$script:font='프리젠테이션 5 Medium'
$content=Get-Content (Join-Path $work 'process_story.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$app=New-Object -ComObject PowerPoint.Application
$source=(Get-ChildItem -LiteralPath (Join-Path $root 'AI') -Filter 'WalkMate*.pptx').FullName
$deck=$app.Presentations.Open($source,-1,0,0)
try{
 $number=0
 foreach($d in $content){
  $number++
  $script:slide=$deck.Slides.Item(2).Duplicate().Item(1)
  $slide.MoveTo($deck.Slides.Count)
  for($i=$slide.Shapes.Count;$i -ge 1;$i--){$slide.Shapes.Item($i).Delete()}
  Text $d.title 34 19 1127 45 28.5 '111111' $true | Out-Null
  Text $d.problemTitle 34 80 553 27 17.25 '111111' $true | Out-Null
  Text $d.problem 34 114 552 72 16.5 | Out-Null
  Text $d.solutionTitle 622 80 544 27 17.25 '111111' $true | Out-Null
  Text $d.solution 622 114 544 72 16.5 | Out-Null
  $centers=@(128,364,600,836,1072)
  for($i=0;$i -lt 4;$i++){
   $r=94;$l=94
   if($d.nodes[$i][1] -eq 'model'){$r=52}
   if($d.nodes[$i+1][1] -eq 'model'){$l=52}
   Line ($centers[$i]+$r) 302 ($centers[$i+1]-$l) 302 '111111' $true | Out-Null
  }
  for($i=0;$i -lt 5;$i++){
   $cx=$centers[$i];$x=$cx-94
   if($d.nodes[$i][1] -eq 'model'){
    $circle=$slide.Shapes.AddShape(9,($cx-52),250,104,104)
    $circle.Fill.ForeColor.RGB=(Color 'FFFFFF');$circle.Line.ForeColor.RGB=(Color '111111');$circle.Line.Weight=2
    Text $d.nodes[$i][0] ($cx-48) 276 96 54 16.5 '111111' $true $true | Out-Null
   }else{
    Box $x 268 188 68 '000000' | Out-Null
    Text $d.nodes[$i][0] ($x+7) 281 174 52 17.25 'FFFFFF' $true $true | Out-Null
   }
   Line $cx 358 $cx 381 '689EFF' | Out-Null
   Text $d.examples[$i][0] $x 395 188 23 13.5 '555555' | Out-Null
   Box $x 425 188 104 '535353' | Out-Null
   Text $d.examples[$i][1] ($x+9) 437 170 90 13.5 'FFFFFF' | Out-Null
  }
  Text $d.bottomTitle 34 560 1125 27 17.25 '111111' $true | Out-Null
  Text $d.bottom 34 595 1125 43 15.75 | Out-Null
  Text '걱정·명언·판단·응답은 과정을 설명하기 위한 가상 예시이며, 실제 실행 결과가 아닙니다.' 34 649 1060 20 12 '555555' | Out-Null
  Text ('{0:00}' -f $number) 1125 639 45 34 25.5 | Out-Null
  $slide.NotesPage.Shapes.Placeholders.Item(2).TextFrame.TextRange.Text=$d.notes
 }
 for($i=3;$i -ge 1;$i--){$deck.Slides.Item($i).Delete()}
 $output=Join-Path $root 'AI\Comfortforu_Process_Natural_Examples.pptx'
 $deck.SaveAs($output,24)
 $warnings=@()
 foreach($s in $deck.Slides){
  $s.Export((Join-Path $renders ("slide-$($s.SlideIndex).png")),'PNG',1600,900)
  foreach($shape in $s.Shapes){if($shape.HasTextFrame -eq -1 -and $shape.TextFrame.HasText -eq -1){if($shape.TextFrame.TextRange.BoundHeight -gt $shape.Height+2){$warnings+="Slide $($s.SlideIndex): $($shape.TextFrame.TextRange.Text)"}}}
 }
 Write-Output "Saved $output; slides=$($deck.Slides.Count); overflow=$($warnings.Count)"
 $warnings | Write-Output
}finally{$deck.Close();[Runtime.InteropServices.Marshal]::ReleaseComObject($deck)|Out-Null;[Runtime.InteropServices.Marshal]::ReleaseComObject($app)|Out-Null}
