#!/usr/bin/env sh
set -e
cd "$(dirname "$0")"
g++ -O2 -std=c++17 -pthread -I./StackRabbit rabbit_cli.cpp -o rabbit_cli
echo "built ./rabbit_cli"
