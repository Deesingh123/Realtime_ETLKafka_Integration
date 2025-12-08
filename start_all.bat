@echo off
REM ============================================================
REM Real-Time Yield Analytics Platform - Startup Script
REM ============================================================

echo.
echo ========================================================
echo   YIELD ANALYTICS PLATFORM - STARTUP
echo ========================================================
echo.

REM Check if Docker is running
echo [1/6] Checking Docker Desktop...
docker info >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo ERROR: Docker Desktop is not running!
    echo Please start Docker Desktop and try again.
    pause
    exit /b 1
)
echo     Docker Desktop is running ✓
echo.

REM Create data directories
echo [2/6] Creating data directories...
if not exist "data\lake\bronze" mkdir data\lake\bronze
if not exist "data\lake\silver" mkdir data\lake\silver
if not exist "data\lake\gold" mkdir data\lake\gold
if not exist "data\checkpoints" mkdir data\checkpoints
echo     Data directories created ✓
echo.

REM Start Docker Compose services
echo [3/6] Starting Docker containers...
echo     This may take 2-3 minutes on first run...
docker-compose up -d
if %ERRORLEVEL% NEQ 0 (
    echo ERROR: Failed to start Docker containers!
    pause
    exit /b 1
)
echo     Containers started ✓
echo.

REM Wait for services to be healthy
echo [4/6] Waiting for services to be ready...
echo     Kafka...
timeout /t 20 /nobreak >nul
echo     ClickHouse...
timeout /t 15 /nobreak >nul
echo     Spark...
timeout /t 10 /nobreak >nul
echo     Services ready ✓
echo.

REM Start Kafka Producer
echo [5/6] Starting Playwright → Kafka producer...
start "Yield Producer" cmd /k "cd scraper && python producer.py"
timeout /t 5 /nobreak >nul
echo     Producer started ✓
echo.

REM Start Spark Streaming Jobs
echo [6/6] Starting Spark streaming jobs...
cd spark-jobs

REM Delta Lake job
start "Spark Delta Lake" cmd /k "spark-submit --packages io.delta:delta-core_2.12:2.4.0,org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.0 streaming_to_delta.py"
timeout /t 3 /nobreak >nul

REM ClickHouse job
start "Spark ClickHouse" cmd /k "spark-submit --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.0 streaming_to_clickhouse.py"
cd ..

echo     Spark jobs started ✓
echo.

REM Display access URLs
echo ========================================================
echo   PLATFORM READY - ACCESS URLS
echo ========================================================
echo.
echo   Grafana Dashboard:     http://localhost:3000
echo                          User: admin / Pass: admin
echo.
echo   Kafka UI:              http://localhost:8080
echo   Spark Master UI:       http://localhost:8085
echo   ClickHouse HTTP:       http://localhost:8123
echo   Superset (optional):   http://localhost:8088
echo.
echo ========================================================
echo   MONITORING
echo ========================================================
echo.
echo   To check container status:  docker ps
echo   To view logs:               docker-compose logs -f [service]
echo   To stop everything:         stop_all.bat
echo.
echo ========================================================
echo.

REM Open Grafana in browser after 30 seconds
echo Opening Grafana dashboard in 30 seconds...
timeout /t 30 /nobreak >nul
start http://localhost:3000

pause