@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
title Hakedis Istasyonu
rem Baska bilgisayarda ilk calistirma: Python ve paketler denetlenir, eksik paket kurulur
rem (yaninda paketler\ klasoru varsa internetsiz kurulur - kurulum paketi ile gelir)
python --version >nul 2>&1
if errorlevel 1 (
  echo Python bulunamadi. python.org/downloads adresinden Python 3.12 kurun
  echo ^(kurulumda "Add python.exe to PATH" kutusunu isaretleyin^), sonra bu dosyayi yeniden calistirin.
  pause
  exit /b 1
)
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 (
  echo Python surumu eski. Python 3.12 kurun ^(python.org/downloads^), sonra bu dosyayi yeniden calistirin.
  pause
  exit /b 1
)
rem requirements.txt surumleri kurulu mu (eksik ya da farkli surum varsa kurulur; guncelleme yeni paket isterse de)
python araclar\paket_denetle.py
if errorlevel 1 (
  set KURULDU=
  if exist "paketler\" (
    echo Gerekli paketler kuruluyor ^(internetsiz - paketler klasorunden^)...
    python -m pip install --no-index --find-links paketler -r requirements.txt && set KURULDU=1
  )
  if not defined KURULDU (
    echo Gerekli paketler internetten kuruluyor...
    python -m pip install -r requirements.txt && set KURULDU=1
  )
  if not defined KURULDU (
    echo Paket kurulumu basarisiz.
    echo - Bilgisayarda Python 3.12 ^(64 bit^) kurulu olmali.
    echo - paketler klasoru eskiyse ya da yoksa internet baglantisi gerekir.
    pause
    exit /b 1
  )
)
if not exist "veri\hakedis.db" python -m uygulama.seed
if not defined HAKEDIS_PORT set HAKEDIS_PORT=8775
echo Hakedis Istasyonu baslatiliyor: http://127.0.0.1:%HAKEDIS_PORT%
echo Kapatmak icin bu pencereyi kapatin ^(kapanista otomatik yedek alinir^).
rem HAKEDIS_TARAYICISIZ=1: tarayici acilmaz (deneme / sinama icin)
if not defined HAKEDIS_TARAYICISIZ start "" http://127.0.0.1:%HAKEDIS_PORT%
python -m uygulama.main
pause
