#!/bin/sh
# Put your server jar (vanilla, Paper, Fabric, Forge or NeoForge) in this folder and name it server.jar
cd "$(dirname "$0")"
if [ ! -f server.jar ]; then
  echo "server.jar not found. Download a Minecraft 1.21+ server jar, put it here and rename it to server.jar."
  exit 1
fi
exec java -Xms2G -Xmx4G -jar server.jar nogui
