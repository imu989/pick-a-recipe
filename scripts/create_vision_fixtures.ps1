$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$taskFixtureRoot = Join-Path $PSScriptRoot '..\tests\fixtures\vision-benchmark'
$taskFixtureCases = Get-Content -LiteralPath (Join-Path $taskFixtureRoot 'cases.json') -Raw -Encoding UTF8 | ConvertFrom-Json
foreach ($taskFixtureCase in $taskFixtureCases) {
    $taskFixtureBitmap = [System.Drawing.Bitmap]::new(1024,768)
    $taskFixtureGraphics = [System.Drawing.Graphics]::FromImage($taskFixtureBitmap)
    $taskFixtureTitleFont = [System.Drawing.Font]::new('Yu Gothic',36,[System.Drawing.FontStyle]::Bold)
    $taskFixtureFont = [System.Drawing.Font]::new('Yu Gothic',[single]$taskFixtureCase.font_size)
    try {
        $taskFixtureGraphics.Clear([System.Drawing.Color]::White)
        $taskFixtureGraphics.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit
        $taskFixtureGraphics.DrawString($taskFixtureCase.title,$taskFixtureTitleFont,[System.Drawing.Brushes]::Black,30,20)
        $taskFixtureY = 120
        foreach ($taskFixtureLine in $taskFixtureCase.lines) {
            $taskFixtureGraphics.DrawString($taskFixtureLine,$taskFixtureFont,[System.Drawing.Brushes]::Black,40,$taskFixtureY)
            $taskFixtureY += 64
        }
        $taskFixtureBitmap.Save((Join-Path $taskFixtureRoot "$($taskFixtureCase.id).png"),[System.Drawing.Imaging.ImageFormat]::Png)
    } finally {
        $taskFixtureGraphics.Dispose()
        $taskFixtureFont.Dispose()
        $taskFixtureTitleFont.Dispose()
        $taskFixtureBitmap.Dispose()
    }
}
Write-Output "Created $($taskFixtureCases.Count) fixed benchmark images"
