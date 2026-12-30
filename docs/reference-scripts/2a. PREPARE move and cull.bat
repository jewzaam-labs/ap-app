@REM === Configuration ===
@set RAW_LIGHT=%Dropbox%\Family Room\Astrophotography\RAW\LIGHT
@set RAW_BIAS=%Dropbox%\Family Room\Astrophotography\RAW\BIAS
@set RAW_DARK=%Dropbox%\Family Room\Astrophotography\RAW\DARK
@set RAW_FLAT=%Dropbox%\Family Room\Astrophotography\RAW\FLAT
@set RAW_CAL=%Dropbox%\Family Room\Astrophotography\RAW
@set DATA_ROOT=F:\Astrophotography\Data
@set REJECT_DIR="%DATA_ROOT%\_Rejects\00_Reject_ap-cull-light"
@set CAL_LIBRARY=%Dropbox%\Family Room\Astrophotography\Data\_Library
@set CAL_OUTPUT=D:\WBPP\_calibration
@set PIXINSIGHT=C:\Program Files\PixInsight\bin\PixInsight.exe


@REM === Step 1: Match secondary rig data with primary rig data
@REM @ap-discover-targetname "%RAW_LIGHT%\Raptor+ASCOM.DSLR" "%RAW_LIGHT%\SQA55+AP26CC" --max-separation 0.5

@REM === Step 2: Preserve header metadata for light frames ===
@py -m ap_preserve_header "%RAW_LIGHT%" --include INSTRUME OFFSET READOUTM GAIN OBJECT

@REM === Step 3: Move light frames to blink directory ===
@py -m ap_move_raw_light_to_blink "%RAW_LIGHT%" "%DATA_ROOT%" --unknown-target UNKNOWN

@REM === Step 4: Cull poor quality frames ===
@py -m ap_cull_light "%DATA_ROOT%\C8H@f1.9+AP26CC\10_Blink" "%REJECT_DIR%" --max-rms 2.0 --auto-accept-percent 100
@py -m ap_cull_light "%DATA_ROOT%\C8H@f1.9+AP26CC\10_Blink" "%REJECT_DIR%" --max-hfr 4.0 --auto-accept-percent 10

@py -m ap_cull_light "%DATA_ROOT%\C9E@f10.0+ZWO ASI2600MM Pro\10_Blink" "%REJECT_DIR%" --max-rms 0.8 --auto-accept-percent 100
@py -m ap_cull_light "%DATA_ROOT%\C9E@f10.0+ZWO ASI2600MM Pro\10_Blink" "%REJECT_DIR%" --max-hfr 6.3 --auto-accept-percent 10

@REM @py -m ap_cull_light "%DATA_ROOT%\C8E@f10.0+ZWO ASI2600MM Pro\10_Blink" "%REJECT_DIR%" --max-rms 2.0 --auto-accept-percent 100
@REM @py -m ap_cull_light "%DATA_ROOT%\C8E@f10.0+ZWO ASI2600MM Pro\10_Blink" "%REJECT_DIR%" --max-hfr 7.0 --auto-accept-percent 30

@REM @py -m ap_cull_light "%DATA_ROOT%\SQA55@f5.3+ATR585M\10_Blink" "%REJECT_DIR%" --max-rms 2.0 --auto-accept-percent 100
@REM @py -m ap_cull_light "%DATA_ROOT%\SQA55@f5.3+ATR585M\10_Blink" "%REJECT_DIR%" --max-hfr 4.0 --auto-accept-percent 10

@REM @py -m ap_cull_light "%DATA_ROOT%\SQA55@f5.3+AP26CC\10_Blink" "%REJECT_DIR%" --max-rms 2.0 --auto-accept-percent 100
@REM @py -m ap_cull_light "%DATA_ROOT%\SQA55@f5.3+AP26CC\10_Blink" "%REJECT_DIR%" --max-hfr 4.0 --auto-accept-percent 10

@REM @py -m ap_cull_light "%DATA_ROOT%\Raptor@f4.5+XSi\10_Blink" "%REJECT_DIR%" --max-rms 2.0 --auto-accept-percent 100
@REM @py -m ap_cull_light "%DATA_ROOT%\Raptor@f4.5+XSi\10_Blink" "%REJECT_DIR%" --max-hfr 4.0 --auto-accept-percent 10

@pause
