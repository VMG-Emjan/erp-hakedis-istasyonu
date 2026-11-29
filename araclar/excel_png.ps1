param([string]$dosya, [string]$klasor, [string[]]$sayfalar)
# Doğrulama aracı (H6): Excel'in kendi çizimiyle sayfaların yazdırma alanını PNG'ye aktarır (CopyPicture → grafik → Export).
$x = New-Object -ComObject Excel.Application
$x.Visible = $false; $x.DisplayAlerts = $false
try {
  $wb = $x.Workbooks.Open($dosya, 0, $true)
  $x.CalculateFull()  # openpyxl ile yazılmış dosyada formül sonuçları saklı değil
  foreach ($ad in $sayfalar) {
    $ws = $wb.Worksheets.Item($ad)
    $ws.Activate()
    $alan = $ws.PageSetup.PrintArea
    if (-not $alan) { $alan = $ws.UsedRange.Address() }
    $r = $ws.Range($alan)
    $r.CopyPicture(1, 2) | Out-Null
    $co = $ws.ChartObjects().Add(0, 0, $r.Width, $r.Height)
    $co.Activate()
    $co.Chart.Paste() | Out-Null
    $hedef = Join-Path $klasor ("{0}.png" -f ($ad -replace '[^\w]', '_'))
    $co.Chart.Export($hedef) | Out-Null
    $co.Delete()
    $hedef
  }
  $wb.Close($false)
} finally { $x.Quit(); [System.Runtime.InteropServices.Marshal]::ReleaseComObject($x) | Out-Null }
