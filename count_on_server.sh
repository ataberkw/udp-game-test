#!/bin/bash
# Run on the server as root while a test runs: counts the packets that really arrive.
# Usage: ./count_on_server.sh [PORT] [SECONDS]
PORT=${1:-29871}; SECONDS_TO_RUN=${2:-50}
DEV=$(ip -o route get 1.1.1.1 | grep -oP 'dev \K\S+')
echo "Counting UDP port $PORT on $DEV for $SECONDS_TO_RUN s..."
timeout "$SECONDS_TO_RUN" tcpdump -ni "$DEV" -q "udp port $PORT" 2>/dev/null |
awk -v port=".$PORT:" '$2 == "IP" { out = index($3 ":", port) > 0; ip = out ? $5 : $3; sub(/\.[0-9]+:?$/, "", ip)
  if (out) o[ip]++; else i[ip]++; all[ip] = 1 }
  END { for (ip in all) printf "%-16s arrived %6d   sent out %6d\n", ip, i[ip], o[ip] }'
