#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
bash -n install.sh
python -m py_compile *.py copy-missing-rips bin/*.py bin/makemkv-*
python test_package.py
python test_results.py
python test_mode.py
python test_rescue.py
python test_star.py
(cd bin && python test_dashboard.py && python test_repeat.py)
node test_cards.js
node test_mode.js
node test_rerip.js
node test_notifications.js
echo 'Tests passed.'
