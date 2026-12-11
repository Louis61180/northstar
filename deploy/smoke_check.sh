#!/usr/bin/env bash
# Northstar 云端部署后一键连通性核验脚本
# 检查项：
#   1. GET /health
#   2. GET /api/items
#   3. POST /api/items（支持 NORTHSTAR_API_TOKEN Bearer 鉴权核验）
#
# 用法示例：
#   bash deploy/smoke_check.sh
#   NORTHSTAR_API_TOKEN="your_token" bash deploy/smoke_check.sh
#   NORTHSTAR_SMOKE_BASE_URL="http://127.0.0.1:8792" NORTHSTAR_API_TOKEN="your_token" bash deploy/smoke_check.sh

set -euo pipefail

BASE_URL="${NORTHSTAR_SMOKE_BASE_URL:-http://127.0.0.1:8792}"
BASE_URL="${BASE_URL%/}"
API_TOKEN="${NORTHSTAR_API_TOKEN:-}"

TMP_BODY="$(mktemp)"
trap 'rm -f "$TMP_BODY"' EXIT

echo "== Northstar Smoke Check (${BASE_URL}) =="

# 1. GET /health
HEALTH_CODE="$(curl -sS -o "$TMP_BODY" -w "%{http_code}" "${BASE_URL}/health")"
HEALTH_BODY="$(cat "$TMP_BODY")"
if [[ "$HEALTH_CODE" != "200" ]] || [[ "$HEALTH_BODY" != *'"status"'*'"ok"'* ]]; then
  echo "[FAIL] GET /health -> HTTP ${HEALTH_CODE}: ${HEALTH_BODY}" >&2
  exit 1
fi
echo "[PASS] GET /health -> HTTP ${HEALTH_CODE}: ${HEALTH_BODY}"

# 2. GET /api/items
ITEMS_CODE="$(curl -sS -o "$TMP_BODY" -w "%{http_code}" "${BASE_URL}/api/items?limit=5")"
ITEMS_BODY="$(cat "$TMP_BODY")"
if [[ "$ITEMS_CODE" != "200" ]] || [[ "$ITEMS_BODY" != "["* ]]; then
  echo "[FAIL] GET /api/items -> HTTP ${ITEMS_CODE}: ${ITEMS_BODY}" >&2
  exit 1
fi
echo "[PASS] GET /api/items -> HTTP ${ITEMS_CODE} (JSON array)"

# 3. POST /api/items
PAYLOAD='{"title":"smoke-check","content":"Northstar cloud deployment smoke check","tags":["smoke"]}'

if [[ -n "$API_TOKEN" ]]; then
  # 验证未携带 Token 时被 401 拦截
  UNAUTH_CODE="$(curl -sS -o "$TMP_BODY" -w "%{http_code}" \
    -X POST "${BASE_URL}/api/items" \
    -H "Content-Type: application/json" \
    -d "$PAYLOAD")"
  if [[ "$UNAUTH_CODE" != "401" ]]; then
    echo "[WARN] POST /api/items (no token) -> HTTP ${UNAUTH_CODE} (expected 401 when NORTHSTAR_API_TOKEN is enabled)"
  else
    echo "[PASS] POST /api/items (no token) -> HTTP 401 (auth guard active)"
  fi

  POST_CODE="$(curl -sS -o "$TMP_BODY" -w "%{http_code}" \
    -X POST "${BASE_URL}/api/items" \
    -H "Content-Type: application/json" \
    -H "Authorization: Bearer ${API_TOKEN}" \
    -d "$PAYLOAD")"
else
  POST_CODE="$(curl -sS -o "$TMP_BODY" -w "%{http_code}" \
    -X POST "${BASE_URL}/api/items" \
    -H "Content-Type: application/json" \
    -d "$PAYLOAD")"
fi

POST_BODY="$(cat "$TMP_BODY")"
if [[ "$POST_CODE" == "401" ]] && [[ -z "$API_TOKEN" ]]; then
  echo "[FAIL] POST /api/items -> HTTP 401: 后端已开启 NORTHSTAR_API_TOKEN 写鉴权，请设置 NORTHSTAR_API_TOKEN 后重跑" >&2
  exit 1
fi
if [[ "$POST_CODE" != "201" && "$POST_CODE" != "200" ]] || [[ "$POST_BODY" != *'"id"'* ]]; then
  echo "[FAIL] POST /api/items -> HTTP ${POST_CODE}: ${POST_BODY}" >&2
  exit 1
fi
echo "[PASS] POST /api/items -> HTTP ${POST_CODE}: ${POST_BODY}"

echo "== All smoke checks passed =="
