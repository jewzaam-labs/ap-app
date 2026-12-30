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

@echo for C8H@f1.9+AP26CC...
@py -m ap_copy_master_to_blink "%CAL_LIBRARY%" "%DATA_ROOT%\C8H@f1.9+AP26CC\10_Blink" --flat-state "%DATA_ROOT%\C8H@f1.9+AP26CC\flat-state.yaml"

@echo for C9E@f10.0+ZWO ASI2600MM Pro...
@py -m ap_copy_master_to_blink "%CAL_LIBRARY%" "%DATA_ROOT%\C9E@f10.0+ZWO ASI2600MM Pro\10_Blink" --flat-state "%DATA_ROOT%\C9E@f10.0+ZWO ASI2600MM Pro\flat-state.yaml"

@REM echo for C8E@f10.0+ZWO ASI2600MM Pro...
@REM py -m ap_copy_master_to_blink "%CAL_LIBRARY%" "%DATA_ROOT%\C8E@f10.0+ZWO ASI2600MM Pro\10_Blink" --flat-state "%DATA_ROOT%\C8E@f10.0+ZWO ASI2600MM Pro\flat-state.yaml"

@REM echo for SQA55@f5.3+ATR585M...
@REM py -m ap_copy_master_to_blink "%CAL_LIBRARY%" "%DATA_ROOT%\SQA55@f5.3+ATR585M\10_Blink" --flat-state "%DATA_ROOT%\SQA55@f5.3+ATR585M\flat-state.yaml"

@REM echo for SQA55@f5.3+AP26CC...
@REM py -m ap_copy_master_to_blink "%CAL_LIBRARY%" "%DATA_ROOT%\SQA55@f5.3+AP26CC\10_Blink" --flat-state "%DATA_ROOT%\SQA55@f5.3+AP26CC\flat-state.yaml"

@REM echo for Raptor@f4.5+XSi...
@REM py -m ap_copy_master_to_blink "%CAL_LIBRARY%" "%DATA_ROOT%\Raptor@f4.5+XSi\10_Blink" --flat-state "%DATA_ROOT%\Raptor@f4.5+XSi\flat-state.yaml"

@pause
