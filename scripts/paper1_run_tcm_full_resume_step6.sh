#!/usr/bin/env bash
# 兼容入口。实现在 doctor/paper1/scripts。
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${here}/../doctor/paper1/scripts/paper1_run_tcm_full_resume_step6.sh" "$@"
