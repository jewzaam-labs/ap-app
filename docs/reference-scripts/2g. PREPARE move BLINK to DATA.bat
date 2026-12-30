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

@echo Moving 'C8H@f1.9+AP26CC' from blink to data...
@py -m ap_move_light_to_data "%DATA_ROOT%\C8H@f1.9+AP26CC\10_Blink" "%DATA_ROOT%\C8H@f1.9+AP26CC\20_Data"

@echo Moving 'C9E@f10.0+ZWO ASI2600MM Pro' from blink to data...
@py -m ap_move_light_to_data "%DATA_ROOT%\C9E@f10.0+ZWO ASI2600MM Pro\10_Blink" "%DATA_ROOT%\C9E@f10.0+ZWO ASI2600MM Pro\20_Data"

@REM echo Moving 'C8E@f10.0+ZWO ASI2600MM Pro' from blink to data...
@REM py -m ap_move_light_to_data "%DATA_ROOT%\C8E@f10.0+ZWO ASI2600MM Pro\10_Blink" "%DATA_ROOT%\C8E@f10.0+ZWO ASI2600MM Pro\20_Data"

@REM echo Moving 'SQA55@f5.3+ATR585M' from blink to data...
@REM py -m ap_move_light_to_data "%DATA_ROOT%\SQA55@f5.3+ATR585M\10_Blink" "%DATA_ROOT%\SQA55@f5.3+ATR585M\20_Data"

@REM echo Moving 'SQA55@f5.3+AP26CC' from blink to data...
@REM py -m ap_move_light_to_data "%DATA_ROOT%\SQA55@f5.3+AP26CC\10_Blink" "%DATA_ROOT%\SQA55@f5.3+AP26CC\20_Data"

@REM echo Moving 'Raptor@f4.5+XSi' from blink to data...
@REM py -m ap_move_light_to_data "%DATA_ROOT%\Raptor@f4.5+XSi\10_Blink" "%DATA_ROOT%\Raptor@f4.5+XSi\20_Data"

@echo Updating database from Data folders.
@py "%DROPBOX%\Family Room\Astrophotography\Data\scripts\database-update.py" --fromdir "F:\Astrophotography\Data\C8H@f1.9+AP26CC\20_Data" --modeCreate
@py "%DROPBOX%\Family Room\Astrophotography\Data\scripts\database-update.py" --fromdir "F:\Astrophotography\Data\C9E@f10.0+ZWO ASI2600MM Pro\20_Data" --modeCreate
@REM py "%DROPBOX%\Family Room\Astrophotography\Data\scripts\database-update.py" --fromdir "F:\Astrophotography\Data\C8E@f10.0+ZWO ASI2600MM Pro\20_Data" --modeCreate
@REM py "%DROPBOX%\Family Room\Astrophotography\Data\scripts\database-update.py" --fromdir "F:\Astrophotography\Data\SQA55@f5.3+ATR585M\20_Data" --modeCreate
@REM py "%DROPBOX%\Family Room\Astrophotography\Data\scripts\database-update.py" --fromdir "F:\Astrophotography\Data\SQA55@f5.3+AP26CC\20_Data" --modeCreate
@REM py "%DROPBOX%\Family Room\Astrophotography\Data\scripts\database-update.py" --fromdir "F:\Astrophotography\Data\Raptor@f4.5+XSi\20_Data" --modeCreate

@echo "SKIPPING Archive until it handles .zip files"
@REM @echo Updating database from Archive data.
@REM @py "%DROPBOX%\Family Room\Astrophotography\Data\scripts\database-update.py" --fromdir "F:\Astrophotography\Data" --createOnly

@echo Updating accepted counts.
@py "%DROPBOX%\Family Room\Astrophotography\Data\scripts\scheduledb-update-accepted.py"

@echo Updating CSV and totals.
@py "%DROPBOX%\Family Room\Astrophotography\Data\scripts\summary.py" --fromdir "F:\Astrophotography\Data\C8H@f1.9+AP26CC\20_Data"
@py "%DROPBOX%\Family Room\Astrophotography\Data\scripts\summary.py" --fromdir "F:\Astrophotography\Data\C9E@f10.0+ZWO ASI2600MM Pro\20_Data"
@REM py "%DROPBOX%\Family Room\Astrophotography\Data\scripts\summary.py" --fromdir "F:\Astrophotography\Data\C8E@f10.0+ZWO ASI2600MM Pro\20_Data"
@REM py "%DROPBOX%\Family Room\Astrophotography\Data\scripts\summary.py" --fromdir "F:\Astrophotography\Data\SQA55@f5.3+ATR585M\20_Data"
@REM py "%DROPBOX%\Family Room\Astrophotography\Data\scripts\summary.py" --fromdir "F:\Astrophotography\Data\SQA55@f5.3+AP26CC\20_Data"
@REM py "%DROPBOX%\Family Room\Astrophotography\Data\scripts\summary.py" --fromdir "F:\Astrophotography\Data\Raptor@f4.5+XSi\20_Data"
@REM py "%DROPBOX%\Family Room\Astrophotography\Data\scripts\summary.py" --fromdir "F:\Astrophotography\Data"

@py "%DROPBOX%\Family Room\Astrophotography\Data\scripts\report.py"

@pause
