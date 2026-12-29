@REM === Configuration ===
@set RAW_LIGHT=%Dropbox%\Family Room\Astrophotography\RAW\LIGHT
@set RAW_BIAS=%Dropbox%\Family Room\Astrophotography\RAW\BIAS
@set RAW_DARK=%Dropbox%\Family Room\Astrophotography\RAW\DARK
@set RAW_FLAT=%Dropbox%\Family Room\Astrophotography\RAW\FLAT
@set RAW_CAL=%Dropbox%\Family Room\Astrophotography\RAW
@set DATA_ROOT=F:\Astrophotography\Data
@set REJECT_DIR=F:\ap_tmp
@set CAL_LIBRARY=%Dropbox%\Family Room\Astrophotography\Data\_Library
@set CAL_OUTPUT=D:\WBPP\_calibration
@set PIXINSIGHT=C:\Program Files\PixInsight\bin\PixInsight.exe

@echo Deleting RAW bias, darks and flats...
@py -m ap_empty_directory "%RAW_BIAS%" --recursive --exclude-regex '\.keep'
@py -m ap_empty_directory "%RAW_DARK%" --recursive --exclude-regex '\.keep'
@py -m ap_empty_directory "%RAW_FLAT%" --recursive --exclude-regex '\.keep'

@echo Deleting calibration output...
@py -m ap_empty_directory "%CAL_OUTPUT%" --recursive --exclude-regex '\.keep'

@pause
