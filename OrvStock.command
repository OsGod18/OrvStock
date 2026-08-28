#!/bin/bash

cd "/Users/jessica/OrvStock"

source venv/bin/activate

python3 app.py &

sleep 2

open http://127.0.0.1:5000