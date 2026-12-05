$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$dir=Join-Path $root 'AI\experiments\pipeline_presentation\.reference'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$source=(Get-ChildItem -LiteralPath (Join-Path $root 'AI') -Filter 'WalkMate*.pptx').FullName
$app=New-Object -ComObject PowerPoint.Application
$deck=$app.Presentations.Open($source,-1,0,0)
try {
 $rows=@()
 foreach($slide in $deck.Slides){
  $slide.Export((Join-Path $dir ("source-$($slide.SlideIndex).png")),'PNG',1600,900)
  foreach($shape in $slide.Shapes){
   if($shape.HasTextFrame -eq -1 -and $shape.TextFrame.HasText -eq -1){
    $r=$shape.TextFrame.TextRange
    $rows+= [pscustomobject]@{slide=$slide.SlideIndex;id=$shape.Id;name=$shape.Name;x=$shape.Left;y=$shape.Top;w=$shape.Width;h=$shape.Height;text=$r.Text;font=$r.Font.Name;size=$r.Font.Size;color=$r.Font.Color.RGB}
   }
  }
 }
 $rows | ConvertTo-Json -Depth 4 | Set-Content (Join-Path $dir 'shapes.json') -Encoding UTF8
 Write-Output "Slides=$($deck.Slides.Count) Size=$($deck.PageSetup.SlideWidth)x$($deck.PageSetup.SlideHeight)"
}finally{$deck.Close();[Runtime.InteropServices.Marshal]::ReleaseComObject($deck)|Out-Null;[Runtime.InteropServices.Marshal]::ReleaseComObject($app)|Out-Null}
