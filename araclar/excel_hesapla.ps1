param([string]$dosya, [string]$hucreler)
# Doğrulama aracı (H10): dosyayı gerçek Excel'de (COM) açar, tam yeniden hesaplatır, istenen hücrelerin değerini JSON verir.
# hucreler: "Ödeme Raporu!AH28;Yeşil Defter!J9" (noktalı virgülle). Dosya salt okunur açılır, kaydedilmez.
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$x = New-Object -ComObject Excel.Application
$x.Visible = $false; $x.DisplayAlerts = $false
try {
  $wb = $x.Workbooks.Open($dosya, 0, $true)
  $x.CalculateFull()
  $sonuc = @{}
  foreach ($h in $hucreler.Split(";")) {
    if (-not $h) { continue }
    $i = $h.LastIndexOf("!")
    $ws = $wb.Worksheets.Item($h.Substring(0, $i))
    $sonuc[$h] = $ws.Range($h.Substring($i + 1)).Value2
  }
  $wb.Close($false)
  $sonuc | ConvertTo-Json -Compress
} finally { $x.Quit(); [System.Runtime.InteropServices.Marshal]::ReleaseComObject($x) | Out-Null }
