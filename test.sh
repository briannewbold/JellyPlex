#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
bash -n install.sh
bash -n touch-kiosk
bash -n touch-token
bash test_touch_kiosk.sh
python test_touch.py
python -m py_compile *.py copy-missing-rips bin/*.py bin/makemkv-*
python test_package.py
python test_results.py
python test_mode.py
python test_disc_plan.py
python test_progress.py
python test_rescue.py
python test_star.py
(cd bin && python test_dashboard.py && python test_repeat.py)
node test_cards.js
node test_mode.js
node test_rerip.js
node test_notifications.js
if [[ ${TOUCH_BROWSER_TEST:-0} == 1 ]]; then python test_touch_browser.py; fi
echo 'Tests passed.'
