$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$work = Join-Path $root 'AI\experiments\pipeline_presentation'
$build = Join-Path $work '.build'
$out = Join-Path $work 'output'
New-Item -ItemType Directory -Force -Path $build,$out | Out-Null
$data = Get-Content (Join-Path $work 'slides.json') -Raw -Encoding UTF8 | ConvertFrom-Json
function Color($hex) { return [Convert]::ToInt32($hex.Substring(0,2),16) + 256*[Convert]::ToInt32($hex.Substring(2,2),16) + 65536*[Convert]::ToInt32($hex.Substring(4,2),16) }
function Text($slide,$value,$x,$y,$w,$h,$size,$color,$bold=$false) {
  $s=$slide.Shapes.AddTextbox(1,$x,$y,$w,$h)
  $s.TextFrame.MarginLeft=0; $s.TextFrame.MarginRight=0
  $s.TextFrame.MarginTop=0; $s.TextFrame.MarginBottom=0
  $s.TextFrame.WordWrap=-1
  $r=$s.TextFrame.TextRange; $r.Text=$value
  $r.Font.Name='Malgun Gothic'; $r.Font.NameFarEast='Malgun Gothic'
  $r.Font.Size=$size; $r.Font.Color.RGB=(Color $color)
  $r.Font.Bold=([int]$bold * -1)
  $r.ParagraphFormat.SpaceAfter=12
  return $s
}
$app=New-Object -ComObject PowerPoint.Application
$deck=$app.Presentations.Add(0)
try {
  $deck.PageSetup.SlideWidth=960; $deck.PageSetup.SlideHeight=540
  $i=0
  foreach($d in $data) {
    $i++
    $s=$deck.Slides.Add($i,12)
    $dark=$d.layout -eq 'cover'
    $bg='FFFFFF'; $fg='202B2A'; $accent='087E76'
    if($dark) { $bg='113C39'; $fg='FFFFFF'; $accent='A3DBB9' }
    $s.FollowMasterBackground=0
    $s.Background.Fill.Solid()
    $s.Background.Fill.ForeColor.RGB=(Color $bg)
    if($dark) {
      Text $s 'COMFORTFORU' 58 54 840 30 19 $accent $true | Out-Null
      Text $s $d.title 58 145 835 155 44 $fg $true | Out-Null
      Text $s $d.body 60 330 820 110 22 $fg | Out-Null
    } else {
      Text $s $d.title 52 38 856 82 32 $fg $true | Out-Null
      if($d.layout -eq 'image') {
        $imagePath = (Resolve-Path $d.image).Path
        $s.Shapes.AddPicture($imagePath,0,-1,54,123,620,387.5) | Out-Null
        Text $s $d.body 708 146 220 310 18 $fg | Out-Null
      } elseif($d.layout -eq 'command') {
        Text $s $d.body 54 127 850 69 20 $fg | Out-Null
        Text $s $d.code 54 213 850 230 17 $accent | Out-Null
        Text $s $d.tail 54 456 850 40 17 $fg | Out-Null
      } elseif($d.layout -eq 'columns') {
        Text $s $d.leftTitle 54 133 402 43 23 $accent $true | Out-Null
        Text $s $d.left 54 194 400 266 20 $fg | Out-Null
        Text $s $d.rightTitle 507 133 402 43 23 $accent $true | Out-Null
        Text $s $d.right 507 194 398 266 20 $fg | Out-Null
      } else {
        Text $s $d.body 54 134 850 322 23 $fg | Out-Null
        if($d.tail) { Text $s $d.tail 54 455 850 42 17 $accent | Out-Null }
      }
    }
    Text $s ('{0:00}' -f $i) 889 505 35 22 12 $accent | Out-Null
    $s.NotesPage.Shapes.Placeholders.Item(2).TextFrame.TextRange.Text=$d.notes
  }
  $file=Join-Path $out 'comfortforu_pipeline_guide.pptx'
  $deck.SaveAs($file,24)
  foreach($slide in $deck.Slides) {
    $slide.Export((Join-Path $build ('slide-{0:00}.png' -f $slide.SlideIndex)),'PNG',1440,810)
  }
  $issues=@()
  foreach($s in $deck.Slides) {
    foreach($shape in $s.Shapes) {
      if($shape.HasTextFrame -eq -1 -and $shape.TextFrame.HasText -eq -1) {
        if($shape.TextFrame.TextRange.BoundHeight -gt $shape.Height+2) { $issues += "Slide $($s.SlideIndex): text height overflow" }
      }
    }
  }
  $issues | ConvertTo-Json | Set-Content (Join-Path $build 'overflow.json') -Encoding UTF8
  Write-Output "Created $file; slides=$($deck.Slides.Count); overflow=$($issues.Count)"
} finally {
  $deck.Close()
  [System.Runtime.InteropServices.Marshal]::ReleaseComObject($deck) | Out-Null
  [System.Runtime.InteropServices.Marshal]::ReleaseComObject($app) | Out-Null
}
