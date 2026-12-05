# Math GP spiker sesi + TikTok yayini icin anahtarlar. Yayin bilgisayarinda calistir; anahtarlar sadece bu PC'de,
# git'e girmeyen dosyalara yazilir (stream/elevenlabs.txt, tiktok.txt, tiktok_user.txt). Bos birakilan atlanir.
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
function Save-Value($name, $value) { [IO.File]::WriteAllText((Join-Path $dir $name), $value.Trim()) }

$k = Read-Host "ElevenLabs API key (istege bagli; bos gecersen ucretsiz Microsoft sesi konusur)"
if ($k.Trim()) { Save-Value "elevenlabs.txt" $k; Write-Host "ElevenLabs tamam" -ForegroundColor Green }

$srv = Read-Host "TikTok LIVE Server URL (rtmp://... ; TikTok LIVE Producer / LIVE Studio)"
if ($srv.Trim()) {
  $key = Read-Host "TikTok Stream Key"
  Save-Value "tiktok.txt" ($srv.Trim().TrimEnd('/') + "/" + $key.Trim())
  Write-Host "TikTok yayin adresi tamam" -ForegroundColor Green
}

$u = Read-Host "TikTok kullanici adi (@ile, yorumlar oyuna girsin)"
if ($u.Trim()) { Save-Value "tiktok_user.txt" $u; Write-Host "TikTok yorumlari tamam" -ForegroundColor Green }
Write-Host "Bitti. Yayini yeniden baslat (MATH-GP-3060.bat)." -ForegroundColor Cyan
