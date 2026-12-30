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

@echo "Preserving headers"
@py -m ap_preserve_header "%RAW_BIAS%" --include INSTRUME OFFSET READOUTM GAIN
@py -m ap_preserve_header "%RAW_DARK%" --include INSTRUME OFFSET READOUTM GAIN
@py -m ap_preserve_header "%RAW_FLAT%" --include INSTRUME OFFSET READOUTM GAIN FILTER

@echo "Calibrating BIAS"
@py -m ap_create_master "%RAW_BIAS%" "%CAL_OUTPUT%\bias" --pixinsight-binary "%PIXINSIGHT%"

@echo "Calibrating DARK"
@py -m ap_create_master "%RAW_DARK%" "%CAL_OUTPUT%\dark" --pixinsight-binary "%PIXINSIGHT%"

@echo "Remove OBJECT from Calibrated Masters"
@REM FlatWizard adds "OBJECT".  removing RA/Dec for convenience
@py -m ap_preserve_header "%CAL_OUTPUT%\bias\master" --remove OBJECT RA OBJCTRA DEC OBJCTDEC
@py -m ap_preserve_header "%CAL_OUTPUT%\dark\master" --remove OBJECT RA OBJCTRA DEC OBJCTDEC

@echo "Copying BIAS to Library"
@py -m ap_move_master_to_library "%CAL_OUTPUT%\bias\master" "%CAL_LIBRARY%"

@echo "Copying DARK to Library"
@py -m ap_move_master_to_library "%CAL_OUTPUT%\dark\master" "%CAL_LIBRARY%"

@echo "Calibrating FLAT"
@py -m ap_create_master "%RAW_FLAT%" "%CAL_OUTPUT%\flat" --pixinsight-binary "%PIXINSIGHT%" --bias-master-dir "%CAL_LIBRARY%\MASTER BIAS" --dark-master-dir "%CAL_LIBRARY%\MASTER DARK"

@echo "Remove OBJECT from Calibrated Masters"
@REM FlatWizard adds "OBJECT".  removing RA/Dec for convenience
@py -m ap_preserve_header "%CAL_OUTPUT%\flat\master" --remove OBJECT RA OBJCTRA DEC OBJCTDEC

@echo "Copying FLAT to Library"
@py -m ap_move_master_to_library "%CAL_OUTPUT%\flat\master" "%CAL_LIBRARY%"

@pause
