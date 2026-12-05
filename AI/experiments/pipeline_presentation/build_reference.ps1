$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$work=Join-Path $root 'AI\experiments\pipeline_presentation'
$renders=Join-Path $work '.reference-output'
New-Item -ItemType Directory -Force -Path $renders | Out-Null
$source=(Get-ChildItem -LiteralPath (Join-Path $root 'AI') -Filter 'WalkMate*.pptx').FullName
$slides=Get-Content (Join-Path $work 'reference_content.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$app=New-Object -ComObject PowerPoint.Application
$deck=$app.Presentations.Open($source,-1,0,0)
try {
 $n=0
 foreach($data in $slides){
  $n++
  $copy=$deck.Slides.Item([int]$data.template).Duplicate().Item(1)
  $copy.MoveTo($deck.Slides.Count)
  $prefix='ai-search-flow-'
  $remove=@('25-1','25-2','25-3','26','27')
  if($data.template -eq 3){$prefix='ai-memory-flow-';$remove=@('25-1','25-2','25-3','25-4','26','27')}
  foreach($key in $remove){try{$copy.Shapes.Item($prefix+$key).Delete()}catch{}}
  foreach($shape in $copy.Shapes){
   if($shape.Line.Visible -eq -1 -and $shape.Line.DashStyle -ne 1){$shape.Line.DashStyle=1}
  }
  foreach($property in $data.text.PSObject.Properties){
   $shape=$copy.Shapes.Item($prefix+$property.Name)
   $size=$shape.TextFrame.TextRange.Font.Size
   $shape.TextFrame.TextRange.Text=$property.Value.Replace("`n","`r")
   $shape.TextFrame.TextRange.Font.Size=$size
  }
  $copy.NotesPage.Shapes.Placeholders.Item(2).TextFrame.TextRange.Text=$data.notes
 }
 for($i=3;$i -ge 1;$i--){$deck.Slides.Item($i).Delete()}
 $output=Join-Path $root 'AI\Comfortforu_AI_App_Process.pptx'
 $deck.SaveAs($output,24)
 $warnings=@()
 foreach($s in $deck.Slides){
  $s.Export((Join-Path $renders ("slide-$($s.SlideIndex).png")),'PNG',1600,900)
  foreach($shape in $s.Shapes){
   if($shape.HasTextFrame -eq -1 -and $shape.TextFrame.HasText -eq -1){
    if($shape.TextFrame.TextRange.BoundHeight -gt $shape.Height+3){$warnings+="Slide $($s.SlideIndex): $($shape.Name) text overflow"}
   }
  }
 }
 Write-Output "Saved $output; slides=$($deck.Slides.Count)"
 $warnings | Write-Output
} finally {$deck.Close();[Runtime.InteropServices.Marshal]::ReleaseComObject($deck)|Out-Null;[Runtime.InteropServices.Marshal]::ReleaseComObject($app)|Out-Null}
