@echo off
REM Put your server jar (vanilla, Paper, Fabric, Forge or NeoForge) in this folder and name it server.jar
if not exist server.jar (
  echo server.jar not found. Download a Minecraft 1.21+ server jar, put it here and rename it to server.jar.
  pause
  exit /b 1
)
java -Xms2G -Xmx4G -jar server.jar nogui
pause
