@echo off
REM AI Job Hunter Agent — daily launcher invoked by Windows Task Scheduler.
REM Routes stdout/stderr into a separate scheduler log so Task Scheduler runs
REM never lose output, and ensures the working directory is correct.

cd /d D:\bhaveshjobagent

REM Make sure logs directory exists
if not exist logs mkdir logs

REM Pick up today's date in YYYY-MM-DD format (locale-tolerant)
for /f "tokens=2 delims==" %%I in ('wmic os get LocalDateTime /value ^| find "="') do set _DT=%%I
set _TODAY=%_DT:~0,4%-%_DT:~4,2%-%_DT:~6,2%

REM Run the pipeline. Append both stdout and stderr to a daily scheduler log.
"C:\Users\yobha\AppData\Local\Programs\Python\Python310\python.exe" main.py >> "logs\scheduler_%_TODAY%.log" 2>&1

exit /b %ERRORLEVEL%
